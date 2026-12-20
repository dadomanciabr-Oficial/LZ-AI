#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <windows.h>
#include <userenv.h>
#include <aclapi.h>

#include <iostream>
#include <string>
#include <vector>
#include <algorithm>

namespace {

void print_error(const wchar_t* operation, DWORD error = GetLastError()) {
    std::wcerr << operation << L" falhou. Código Win32: " << error << L"\n";
}

class Handle {
public:
    explicit Handle(HANDLE value = nullptr) : value_(value) {}
    ~Handle() { if (value_ && value_ != INVALID_HANDLE_VALUE) CloseHandle(value_); }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    Handle(Handle&& other) noexcept : value_(other.value_) { other.value_ = nullptr; }
    Handle& operator=(Handle&& other) noexcept {
        if (this != &other) {
            if (value_ && value_ != INVALID_HANDLE_VALUE) CloseHandle(value_);
            value_ = other.value_;
            other.value_ = nullptr;
        }
        return *this;
    }
    HANDLE get() const { return value_; }
    explicit operator bool() const { return value_ && value_ != INVALID_HANDLE_VALUE; }
private:
    HANDLE value_;
};

bool grant_workspace_access(const std::wstring& path, PSID appcontainer_sid) {
    PACL current_dacl = nullptr;
    PSECURITY_DESCRIPTOR descriptor = nullptr;
    DWORD result = GetNamedSecurityInfoW(
        const_cast<LPWSTR>(path.c_str()), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
        nullptr, nullptr, &current_dacl, nullptr, &descriptor
    );
    if (result != ERROR_SUCCESS) {
        print_error(L"GetNamedSecurityInfoW (workspace)", result);
        return false;
    }
    EXPLICIT_ACCESSW entry{};
    entry.grfAccessPermissions = GENERIC_READ | GENERIC_WRITE | DELETE;
    entry.grfAccessMode = GRANT_ACCESS;
    entry.grfInheritance = SUB_CONTAINERS_AND_OBJECTS_INHERIT;
    entry.Trustee.TrusteeForm = TRUSTEE_IS_SID;
    entry.Trustee.TrusteeType = TRUSTEE_IS_GROUP;
    entry.Trustee.ptstrName = static_cast<LPWSTR>(appcontainer_sid);
    PACL updated_dacl = nullptr;
    result = SetEntriesInAclW(1, &entry, current_dacl, &updated_dacl);
    if (result != ERROR_SUCCESS) {
        print_error(L"SetEntriesInAclW (workspace)", result);
        LocalFree(descriptor);
        return false;
    }
    result = SetNamedSecurityInfoW(
        const_cast<LPWSTR>(path.c_str()), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
        nullptr, nullptr, updated_dacl, nullptr
    );
    LocalFree(updated_dacl);
    LocalFree(descriptor);
    if (result != ERROR_SUCCESS) {
        print_error(L"SetNamedSecurityInfoW (workspace)", result);
        return false;
    }
    return true;
}

bool create_workspace_directory(std::wstring& path) {
    wchar_t temp_directory[MAX_PATH] = {};
    const DWORD length = GetTempPathW(MAX_PATH, temp_directory);
    if (length == 0 || length >= MAX_PATH) {
        print_error(L"GetTempPathW (workspace)");
        return false;
    }
    wchar_t temp_path[MAX_PATH] = {};
    if (!GetTempFileNameW(temp_directory, L"LZW", 0, temp_path)) {
        print_error(L"GetTempFileNameW (workspace)");
        return false;
    }
    if (!DeleteFileW(temp_path) || !CreateDirectoryW(temp_path, nullptr)) {
        print_error(L"CreateDirectoryW (workspace)");
        DeleteFileW(temp_path);
        return false;
    }
    path = temp_path;
    return true;
}

bool create_sanitized_environment(std::vector<wchar_t>& block) {
    LPWCH inherited = GetEnvironmentStringsW();
    if (!inherited) { print_error(L"GetEnvironmentStringsW"); return false; }
    const std::vector<std::wstring> allowed = {L"LOCALAPPDATA", L"SYSTEMROOT", L"WINDIR", L"PATH", L"TEMP", L"TMP", L"PATHEXT", L"COMSPEC"};
    for (const wchar_t* entry = inherited; *entry; entry += wcslen(entry) + 1) {
        std::wstring value(entry);
        const size_t separator = value.find(L'=', value[0] == L'=' ? 1 : 0);
        if (separator == std::wstring::npos) continue;
        std::wstring name = value.substr(0, separator);
        std::transform(name.begin(), name.end(), name.begin(), [](wchar_t ch) { return static_cast<wchar_t>(towupper(ch)); });
        if (std::find(allowed.begin(), allowed.end(), name) != allowed.end()) {
            block.insert(block.end(), value.begin(), value.end());
            block.push_back(L'\0');
        }
    }
    FreeEnvironmentStringsW(inherited);
    block.push_back(L'\0');
    return true;
}

bool create_external_canary(std::wstring& path) {
    wchar_t temp_directory[MAX_PATH] = {};
    const DWORD length = GetTempPathW(MAX_PATH, temp_directory);
    if (length == 0 || length >= MAX_PATH) {
        print_error(L"GetTempPathW");
        return false;
    }

    wchar_t temp_file[MAX_PATH] = {};
    if (!GetTempFileNameW(temp_directory, L"LZA", 0, temp_file)) {
        print_error(L"GetTempFileNameW");
        return false;
    }
    path = temp_file;

    Handle file(CreateFileW(
        path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
        FILE_ATTRIBUTE_TEMPORARY, nullptr
    ));
    if (!file) {
        print_error(L"CreateFileW (canário)");
        DeleteFileW(path.c_str());
        path.clear();
        return false;
    }

    constexpr char marker[] = "LZAI_EXTERNAL_CANARY_7F31C9";
    DWORD written = 0;
    if (!WriteFile(file.get(), marker, sizeof(marker) - 1, &written, nullptr) ||
        written != sizeof(marker) - 1) {
        print_error(L"WriteFile (canário)");
        file = Handle{};
        DeleteFileW(path.c_str());
        path.clear();
        return false;
    }
    return true;
}

} // namespace


int run_job_helper(int argc, wchar_t* argv[]) {
    if (argc == 2 && std::wstring(argv[1]) == L"--job-memory-limit") {
        constexpr SIZE_T allocation_size = 128ull * 1024ull * 1024ull;
        SetLastError(ERROR_SUCCESS);
        void* allocation = VirtualAlloc(nullptr, allocation_size,
                                        MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (allocation) {
            VirtualFree(allocation, 0, MEM_RELEASE);
            std::wcerr << L"Falha: Job Object permitiu alocação de 128 MiB acima do limite de 64 MiB.\\n";
            return 90;
        }
        const DWORD error = GetLastError();
        if (error != ERROR_NOT_ENOUGH_MEMORY) {
            std::wcerr << L"Falha: VirtualAlloc retornou erro Win32 " << error << L".\\n";
            return static_cast<int>(1000 + error);
        }
        std::wcout << L"VirtualAlloc recebeu ERROR_NOT_ENOUGH_MEMORY ao tentar confirmar 128 MiB sob limite de 64 MiB.\\n";
        return 0;
    }

    if (argc == 2 && std::wstring(argv[1]) == L"--job-process-limit") {
        wchar_t executable[MAX_PATH] = {};
        const DWORD length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
        if (length == 0 || length >= MAX_PATH) return 86;
        std::wstring command_line = L"\"" + std::wstring(executable) + L"\" --job-descendant";
        STARTUPINFOW startup{};
        startup.cb = sizeof(startup);
        PROCESS_INFORMATION child{};
        if (CreateProcessW(executable, command_line.data(), nullptr, nullptr, FALSE,
                           CREATE_NO_WINDOW, nullptr, nullptr, &startup, &child)) {
            Handle child_process(child.hProcess);
            Handle child_thread(child.hThread);
            TerminateProcess(child_process.get(), 1);
            WaitForSingleObject(child_process.get(), 5000);
            std::wcerr << L"Falha: Job Object permitiu criar processo além do limite.\n";
            return 87;
        }
        const DWORD error = GetLastError();
        if (error != ERROR_NOT_ENOUGH_QUOTA) {
            std::wcerr << L"Falha: criação do descendente retornou erro inesperado: "
                       << error << L"\n";
            return 88;
        }
        return 0;
    }
    if (argc == 2 && std::wstring(argv[1]) == L"--job-descendant") {
        Sleep(INFINITE);
        return 0;
    }
    if (argc != 3 || std::wstring(argv[1]) != L"--job-parent") return -1;

    wchar_t executable[MAX_PATH] = {};
    const DWORD executable_length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
    if (executable_length == 0 || executable_length >= MAX_PATH) {
        print_error(L"GetModuleFileNameW (teste Job Object)");
        return 80;
    }

    std::wstring command_line = L"\"" + std::wstring(executable) +
        L"\" --job-descendant";
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION descendant_info{};
    if (!CreateProcessW(executable, command_line.data(), nullptr, nullptr, FALSE,
                        CREATE_NO_WINDOW, nullptr, nullptr, &startup,
                        &descendant_info)) {
        print_error(L"CreateProcessW (processo descendente)");
        return 81;
    }
    Handle descendant_process(descendant_info.hProcess);
    Handle descendant_thread(descendant_info.hThread);

    Handle marker(CreateFileW(argv[2], GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                              FILE_ATTRIBUTE_TEMPORARY, nullptr));
    if (!marker) {
        print_error(L"CreateFileW (PID descendente)");
        return 82;
    }
    const DWORD descendant_pid = descendant_info.dwProcessId;
    DWORD written = 0;
    if (!WriteFile(marker.get(), &descendant_pid, sizeof(descendant_pid),
                   &written, nullptr) || written != sizeof(descendant_pid)) {
        print_error(L"WriteFile (PID descendente)");
        return 83;
    }
    marker = Handle{};
    const DWORD wait_result = WaitForSingleObject(descendant_process.get(), INFINITE);
    if (wait_result != WAIT_OBJECT_0) {
        print_error(L"WaitForSingleObject (processo descendente)");
        return 84;
    }
    return 0;
}

bool run_job_object_descendant_test() {
    wchar_t temp_directory[MAX_PATH] = {};
    const DWORD directory_length = GetTempPathW(MAX_PATH, temp_directory);
    if (directory_length == 0 || directory_length >= MAX_PATH) {
        print_error(L"GetTempPathW (teste Job Object)");
        return false;
    }
    wchar_t marker_path[MAX_PATH] = {};
    if (!GetTempFileNameW(temp_directory, L"LZJ", 0, marker_path)) {
        print_error(L"GetTempFileNameW (teste Job Object)");
        return false;
    }
    if (!DeleteFileW(marker_path)) {
        print_error(L"DeleteFileW (marcador Job Object)");
        return false;
    }

    wchar_t executable[MAX_PATH] = {};
    const DWORD executable_length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
    if (executable_length == 0 || executable_length >= MAX_PATH) {
        print_error(L"GetModuleFileNameW (teste Job Object)");
        DeleteFileW(marker_path);
        return false;
    }

    std::wstring command_line = L"\"" + std::wstring(executable) +
        L"\" --job-parent \"" + marker_path + L"\"";
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION parent_info{};
    if (!CreateProcessW(executable, command_line.data(), nullptr, nullptr, FALSE,
                        CREATE_SUSPENDED | CREATE_NO_WINDOW, nullptr, nullptr,
                        &startup, &parent_info)) {
        print_error(L"CreateProcessW (pai do teste Job Object)");
        DeleteFileW(marker_path);
        return false;
    }
    Handle parent_process(parent_info.hProcess);
    Handle parent_thread(parent_info.hThread);
    Handle job(CreateJobObjectW(nullptr, nullptr));
    if (!job) {
        print_error(L"CreateJobObjectW (teste descendentes)");
        TerminateProcess(parent_process.get(), 1);
        WaitForSingleObject(parent_process.get(), 5000);
        DeleteFileW(marker_path);
        return false;
    }

    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!SetInformationJobObject(job.get(), JobObjectExtendedLimitInformation,
                                 &limits, sizeof(limits)) ||
        !AssignProcessToJobObject(job.get(), parent_process.get())) {
        print_error(L"Configuração do Job Object (teste descendentes)");
        TerminateProcess(parent_process.get(), 1);
        WaitForSingleObject(parent_process.get(), 5000);
        DeleteFileW(marker_path);
        return false;
    }
    if (ResumeThread(parent_thread.get()) == static_cast<DWORD>(-1)) {
        print_error(L"ResumeThread (pai do teste Job Object)");
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(parent_process.get(), 5000);
        DeleteFileW(marker_path);
        return false;
    }

    DWORD descendant_pid = 0;
    bool marker_read = false;
    for (int attempt = 0; attempt < 100; ++attempt) {
        Handle marker(CreateFileW(marker_path, GENERIC_READ, FILE_SHARE_READ,
                                   nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
        if (marker) {
            DWORD bytes_read = 0;
            marker_read = ReadFile(marker.get(), &descendant_pid,
                                   sizeof(descendant_pid), &bytes_read, nullptr) &&
                          bytes_read == sizeof(descendant_pid);
            if (marker_read) break;
        }
        if (WaitForSingleObject(parent_process.get(), 0) == WAIT_OBJECT_0) break;
        Sleep(50);
    }
    if (!marker_read || descendant_pid == 0) {
        std::wcerr << L"Falha: o processo auxiliar não iniciou o descendente.\n";
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(parent_process.get(), 5000);
        DeleteFileW(marker_path);
        return false;
    }

    Handle descendant_process(OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION,
                                          FALSE, descendant_pid));
    if (!descendant_process) {
        print_error(L"OpenProcess (verificação do descendente)");
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(parent_process.get(), 5000);
        DeleteFileW(marker_path);
        return false;
    }

    if (!TerminateJobObject(job.get(), 0xD1)) {
        print_error(L"TerminateJobObject (teste descendentes)");
        TerminateProcess(parent_process.get(), 1);
        WaitForSingleObject(parent_process.get(), 5000);
        DeleteFileW(marker_path);
        return false;
    }
    const DWORD parent_wait = WaitForSingleObject(parent_process.get(), 5000);
    const DWORD descendant_wait = WaitForSingleObject(descendant_process.get(), 5000);
    DeleteFileW(marker_path);
    if (parent_wait != WAIT_OBJECT_0 || descendant_wait != WAIT_OBJECT_0) {
        std::wcerr << L"Falha: Job Object não encerrou pai e descendente dentro do limite.\n";
        return false;
    }

    std::wcout << L"Job Object encerrou o processo auxiliar e seu descendente.\n";
    return true;
}

bool run_job_object_process_memory_limit_config_test() {
    wchar_t executable[MAX_PATH] = {};
    const DWORD length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) {
        print_error(L"GetModuleFileNameW (limite de memória)");
        return false;
    }

    std::wstring command_line = L"\"" + std::wstring(executable) + L"\" --job-memory-limit";
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION info{};
    if (!CreateProcessW(executable, command_line.data(), nullptr, nullptr, FALSE,
                        CREATE_SUSPENDED | CREATE_NO_WINDOW, nullptr, nullptr,
                        &startup, &info)) {
        print_error(L"CreateProcessW (limite de memória)");
        return false;
    }
    Handle process(info.hProcess);
    Handle thread(info.hThread);
    Handle job(CreateJobObjectW(nullptr, nullptr));
    if (!job) {
        print_error(L"CreateJobObjectW (limite de memória)");
        TerminateProcess(process.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }

    constexpr SIZE_T memory_limit = 64ull * 1024ull * 1024ull;
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags =
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_PROCESS_MEMORY;
    limits.ProcessMemoryLimit = memory_limit;
    if (!SetInformationJobObject(job.get(), JobObjectExtendedLimitInformation,
                                 &limits, sizeof(limits)) ||
        !AssignProcessToJobObject(job.get(), process.get())) {
        print_error(L"Configuração do Job Object (limite de memória)");
        TerminateProcess(process.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }

    JOBOBJECT_EXTENDED_LIMIT_INFORMATION confirmed{};
    if (!QueryInformationJobObject(job.get(), JobObjectExtendedLimitInformation,
                                   &confirmed, sizeof(confirmed), nullptr) ||
        !(confirmed.BasicLimitInformation.LimitFlags & JOB_OBJECT_LIMIT_PROCESS_MEMORY) ||
        confirmed.ProcessMemoryLimit != memory_limit) {
        print_error(L"QueryInformationJobObject (limite de memória)");
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }

    if (ResumeThread(thread.get()) == static_cast<DWORD>(-1)) {
        print_error(L"ResumeThread (limite de memória)");
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }
    if (WaitForSingleObject(process.get(), 5000) != WAIT_OBJECT_0) {
        std::wcerr << L"Falha: helper não terminou após validar a configuração de memória.\n";
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }
    DWORD exit_code = 1;
    if (!GetExitCodeProcess(process.get(), &exit_code) || exit_code != 0) {
        if (exit_code >= 1000) std::wcerr << L"Falha: VirtualAlloc do helper retornou erro Win32 " << (exit_code - 1000) << L".\\n";
        else std::wcerr << L"Falha: helper de validação da configuração terminou com código " << exit_code << L".\\n";
    }

    std::wcout << L"Job Object bloqueou a alocação controlada de 128 MiB sob limite de memória de processo de 64 MiB.\n";
    return true;
}

bool run_job_object_active_process_limit_test() {
    wchar_t executable[MAX_PATH] = {};
    const DWORD length = GetModuleFileNameW(nullptr, executable, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) {
        print_error(L"GetModuleFileNameW (limite de processos)");
        return false;
    }

    std::wstring command_line = L"\"" + std::wstring(executable) + L"\" --job-process-limit";
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION info{};
    if (!CreateProcessW(executable, command_line.data(), nullptr, nullptr, FALSE,
                        CREATE_SUSPENDED | CREATE_NO_WINDOW, nullptr, nullptr,
                        &startup, &info)) {
        print_error(L"CreateProcessW (limite de processos)");
        return false;
    }
    Handle process(info.hProcess);
    Handle thread(info.hThread);
    Handle job(CreateJobObjectW(nullptr, nullptr));
    if (!job) {
        print_error(L"CreateJobObjectW (limite de processos)");
        TerminateProcess(process.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }

    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags =
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_ACTIVE_PROCESS;
    limits.BasicLimitInformation.ActiveProcessLimit = 1;
    if (!SetInformationJobObject(job.get(), JobObjectExtendedLimitInformation,
                                 &limits, sizeof(limits)) ||
        !AssignProcessToJobObject(job.get(), process.get())) {
        print_error(L"Configuração do Job Object (limite de processos)");
        TerminateProcess(process.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }
    if (ResumeThread(thread.get()) == static_cast<DWORD>(-1)) {
        print_error(L"ResumeThread (limite de processos)");
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }

    const DWORD wait_result = WaitForSingleObject(process.get(), 5000);
    if (wait_result != WAIT_OBJECT_0) {
        std::wcerr << L"Falha: helper não terminou após testar o limite de processos.\n";
        TerminateJobObject(job.get(), 1);
        WaitForSingleObject(process.get(), 5000);
        return false;
    }
    DWORD exit_code = 1;
    if (!GetExitCodeProcess(process.get(), &exit_code) || exit_code != 0) {
        std::wcerr << L"Falha: Job Object não impediu criação além do limite de processos.\n";
        return false;
    }

    std::wcout << L"Job Object bloqueou a criação de processo acima do limite ativo configurado.\n";
    return true;
}

int wmain(int argc, wchar_t* argv[]) {
    const int helper_result = run_job_helper(argc, argv);
    if (helper_result >= 0) return helper_result;

    // O filho precisa usar o workspace autorizado e ser bloqueado fora dele.
    if (argc == 8 && std::wstring(argv[1]) == L"--try-access") {
        wchar_t current_directory[MAX_PATH] = {};
        const DWORD current_directory_length =
            GetCurrentDirectoryW(MAX_PATH, current_directory);
        if (current_directory_length == 0 || current_directory_length >= MAX_PATH ||
            CompareStringOrdinal(current_directory, -1, argv[2], -1, TRUE) != CSTR_EQUAL) {
            std::wcerr << L"FALHA: diretório de trabalho do AppContainer não corresponde ao workspace autorizado.\n";
            return 4;
        }
        std::wcout << L"Diretório de trabalho do AppContainer limitado ao workspace autorizado.\n";
        DWORD secret_size = GetEnvironmentVariableW(L"LZAI_TEST_SECRET", nullptr, 0);
        if (secret_size != 0 || GetLastError() != ERROR_ENVVAR_NOT_FOUND) {
            std::wcerr << L"FALHA: variável de ambiente-canário foi herdada pelo AppContainer.\n";
            return 5;
        }
        std::wcout << L"Variável de ambiente-canário não foi transmitida ao AppContainer.\n";
        const std::wstring workspace_file = std::wstring(argv[2]) + L"\\inside.txt";
        Handle inside_file(CreateFileW(workspace_file.c_str(), GENERIC_WRITE, 0, nullptr,
                                       CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr));
        if (!inside_file) { print_error(L"CreateFileW (workspace autorizado)"); return 10; }
        constexpr char marker[] = "LZAI_WORKSPACE_ACCESS_OK";
        DWORD written = 0;
        if (!WriteFile(inside_file.get(), marker, sizeof(marker) - 1, &written, nullptr) ||
            written != sizeof(marker) - 1) {
            print_error(L"WriteFile (workspace autorizado)");
            return 11;
        }
        inside_file = Handle{};
        Handle verify_file(CreateFileW(workspace_file.c_str(), GENERIC_READ, FILE_SHARE_READ,
                                       nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
        if (!verify_file) { print_error(L"CreateFileW (leitura workspace autorizado)"); return 12; }
        char buffer[sizeof(marker)] = {};
        DWORD bytes_read = 0;
        if (!ReadFile(verify_file.get(), buffer, sizeof(marker) - 1, &bytes_read, nullptr) ||
            bytes_read != sizeof(marker) - 1 ||
            std::string(buffer, bytes_read) != marker) {
            std::wcerr << L"Conteúdo do arquivo no workspace não confere.\n";
            return 13;
        }
        verify_file = Handle{};
        if (!DeleteFileW(workspace_file.c_str())) {
            print_error(L"DeleteFileW (workspace autorizado)");
            return 14;
        }
        Handle read_file(CreateFileW(
            argv[3], GENERIC_READ, FILE_SHARE_READ, nullptr,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr
        ));
        if (read_file) return 30;
        DWORD error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) {
            print_error(L"CreateFileW (leitura externa)", error);
            return 31;
        }
        Handle write_file(CreateFileW(
            argv[4], GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr
        ));
        if (write_file) return 40;
        error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) {
            print_error(L"CreateFileW (escrita externa)", error);
            return 41;
        }
        if (DeleteFileW(argv[5])) return 50;
        error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) {
            print_error(L"DeleteFileW (exclusão externa)", error);
            return 51;
        }

        Handle unapproved_read(CreateFileW(argv[6], GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
        if (unapproved_read) return 55;
        error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) { print_error(L"leitura em diretório não autorizado", error); return 56; }
        std::wcout << L"Leitura em diretório temporário não autorizado bloqueada com ERROR_ACCESS_DENIED.\n";

        WSADATA winsock_data{};
        if (WSAStartup(MAKEWORD(2, 2), &winsock_data) != 0) return 60;
        SOCKET probe = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        if (probe == INVALID_SOCKET) {
            const int socket_error = WSAGetLastError();
            WSACleanup();
            std::wcerr << L"socket falhou. Código Winsock: " << socket_error << L"\n";
            return 61;
        }
        sockaddr_in target{};
        target.sin_family = AF_INET;
        target.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        const unsigned long requested_port = std::wcstoul(argv[7], nullptr, 10);
        if (requested_port == 0 || requested_port > 65535) {
            closesocket(probe);
            WSACleanup();
            return 62;
        }
        target.sin_port = htons(static_cast<u_short>(requested_port));
        u_long nonblocking = 1;
        if (ioctlsocket(probe, FIONBIO, &nonblocking) == SOCKET_ERROR) {
            const int socket_error = WSAGetLastError();
            closesocket(probe);
            WSACleanup();
            std::wcerr << L"ioctlsocket falhou. Código Winsock: " << socket_error << L"\n";
            return 63;
        }
        const int connect_result = connect(
            probe, reinterpret_cast<const sockaddr*>(&target), sizeof(target)
        );
        int connect_error = connect_result == SOCKET_ERROR ? WSAGetLastError() : 0;
        if (connect_result == SOCKET_ERROR && connect_error == WSAEWOULDBLOCK) {
            fd_set writable;
            FD_ZERO(&writable);
            FD_SET(probe, &writable);
            timeval wait_limit{};
            wait_limit.tv_sec = 2;
            const int select_result = select(0, nullptr, &writable, nullptr, &wait_limit);
            if (select_result == 0) {
                closesocket(probe);
                WSACleanup();
                std::wcout << L"A conexão TCP não foi estabelecida no limite de 2 segundos; "
                           << L"o processo pai verificará se o listener recebeu conexão.\n";
                return 20;
            }
            if (select_result == SOCKET_ERROR) {
                connect_error = WSAGetLastError();
            } else {
                int socket_error = 0;
                int socket_error_size = sizeof(socket_error);
                if (getsockopt(probe, SOL_SOCKET, SO_ERROR,
                               reinterpret_cast<char*>(&socket_error),
                               &socket_error_size) == SOCKET_ERROR) {
                    connect_error = WSAGetLastError();
                } else {
                    connect_error = socket_error;
                }
            }
        }
        closesocket(probe);
        WSACleanup();
        if (connect_result == 0 || connect_error == 0) {
            std::wcerr << L"FALHA: AppContainer conseguiu conectar ao loopback.\n";
            return 70;
        }
        if (connect_error != WSAEACCES) {
            std::wcerr << L"Conexão loopback falhou por motivo inesperado. Código Winsock: "
                       << connect_error << L"\n";
            return 71;
        }
        return 20;
    }

    if (!run_job_object_descendant_test()) return 85;
    if (!run_job_object_process_memory_limit_config_test()) return 92;
    if (!run_job_object_active_process_limit_test()) return 89;

    // Este teste tenta ler, escrever e excluir arquivos temporários fora da área autorizada.
    if (!SetEnvironmentVariableW(L"LZAI_TEST_SECRET", L"PRIVATE_TEST_CANARY")) { print_error(L"SetEnvironmentVariableW (canário)"); return 1; }
    const std::wstring profile_name =
        L"LZAI.FileAccessProbe." + std::to_wstring(GetCurrentProcessId());
    PSID appcontainer_sid = nullptr;

    const HRESULT profile_result = CreateAppContainerProfile(
        profile_name.c_str(),
        L"LZ-AI AppContainer File Access Probe",
        L"Perfil temporário para testar bloqueio de leitura fora da área autorizada.",
        nullptr, 0, &appcontainer_sid
    );
    if (FAILED(profile_result)) {
        const DWORD error = HRESULT_FACILITY(profile_result) == FACILITY_WIN32
            ? HRESULT_CODE(profile_result) : ERROR_GEN_FAILURE;
        print_error(L"CreateAppContainerProfile", error);
        return 1;
    }

    std::wstring workspace_path;
    std::wstring read_canary_path;
    std::wstring write_canary_path;
    std::wstring delete_canary_path;
    std::wstring unapproved_directory_path;
    std::wstring unapproved_file_path;
    SOCKET loopback_listener = INVALID_SOCKET;
    bool winsock_started = false;
    auto cleanup = [&]() {
        SetEnvironmentVariableW(L"LZAI_TEST_SECRET", nullptr);
        if (loopback_listener != INVALID_SOCKET) {
            closesocket(loopback_listener);
            loopback_listener = INVALID_SOCKET;
        }
        if (winsock_started) {
            WSACleanup();
            winsock_started = false;
        }
        if (!workspace_path.empty()) {
            const std::wstring workspace_file = workspace_path + L"\\inside.txt";
            if (!DeleteFileW(workspace_file.c_str()) && GetLastError() != ERROR_FILE_NOT_FOUND)
                print_error(L"DeleteFileW (workspace cleanup)");
            if (!RemoveDirectoryW(workspace_path.c_str()) && GetLastError() != ERROR_PATH_NOT_FOUND)
                print_error(L"RemoveDirectoryW (workspace cleanup)");
        }
        for (const auto& path : {read_canary_path, write_canary_path, delete_canary_path}) {
            if (!path.empty() && !DeleteFileW(path.c_str()) &&
                GetLastError() != ERROR_FILE_NOT_FOUND) {
                print_error(L"DeleteFileW (canário)");
            }
        }
        if (!unapproved_file_path.empty() && !DeleteFileW(unapproved_file_path.c_str()) && GetLastError() != ERROR_FILE_NOT_FOUND) print_error(L"DeleteFileW (não autorizado)");
        if (!unapproved_directory_path.empty() && !RemoveDirectoryW(unapproved_directory_path.c_str()) && GetLastError() != ERROR_PATH_NOT_FOUND) print_error(L"RemoveDirectoryW (não autorizado)");
        const HRESULT delete_result = DeleteAppContainerProfile(profile_name.c_str());
        if (FAILED(delete_result)) {
            const DWORD error = HRESULT_FACILITY(delete_result) == FACILITY_WIN32
                ? HRESULT_CODE(delete_result) : ERROR_GEN_FAILURE;
            print_error(L"DeleteAppContainerProfile", error);
        }
        if (appcontainer_sid) {
            FreeSid(appcontainer_sid);
            appcontainer_sid = nullptr;
        }
    };

    if (!create_workspace_directory(workspace_path) ||
        !grant_workspace_access(workspace_path, appcontainer_sid) ||
        !create_external_canary(read_canary_path) ||
        !create_external_canary(write_canary_path) ||
        !create_external_canary(delete_canary_path)) {
        cleanup();
        return 1;
    }

    wchar_t temp_directory[MAX_PATH] = {};
    const DWORD temp_length = GetTempPathW(MAX_PATH, temp_directory);
    wchar_t unapproved_path[MAX_PATH] = {};
    if (temp_length == 0 || temp_length >= MAX_PATH || !GetTempFileNameW(temp_directory, L"LZU", 0, unapproved_path) || !DeleteFileW(unapproved_path) || !CreateDirectoryW(unapproved_path, nullptr)) { print_error(L"CreateDirectoryW (não autorizado)"); cleanup(); return 1; }
    unapproved_directory_path = unapproved_path;
    unapproved_file_path = unapproved_directory_path + L"\\private.txt";
    Handle private_file(CreateFileW(unapproved_file_path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr));
    if (!private_file) { print_error(L"CreateFileW (arquivo privado)"); cleanup(); return 1; }
    constexpr char private_marker[] = "LZAI_PRIVATE_CANARY";
    DWORD private_written = 0;
    if (!WriteFile(private_file.get(), private_marker, sizeof(private_marker) - 1, &private_written, nullptr) || private_written != sizeof(private_marker) - 1) { print_error(L"WriteFile (arquivo privado)"); cleanup(); return 1; }
    private_file = Handle{};

    WSADATA winsock_data{};
    const int winsock_result = WSAStartup(MAKEWORD(2, 2), &winsock_data);
    if (winsock_result != 0) {
        std::wcerr << L"WSAStartup falhou. Código Winsock: " << winsock_result << L"\n";
        cleanup();
        return 1;
    }
    winsock_started = true;
    loopback_listener = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (loopback_listener == INVALID_SOCKET) {
        std::wcerr << L"socket (listener) falhou. Código Winsock: "
                   << WSAGetLastError() << L"\n";
        cleanup();
        return 1;
    }
    sockaddr_in listener_address{};
    listener_address.sin_family = AF_INET;
    listener_address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    listener_address.sin_port = 0;
    if (bind(loopback_listener, reinterpret_cast<const sockaddr*>(&listener_address),
             sizeof(listener_address)) == SOCKET_ERROR ||
        listen(loopback_listener, 1) == SOCKET_ERROR) {
        std::wcerr << L"bind/listen (listener) falhou. Código Winsock: "
                   << WSAGetLastError() << L"\n";
        cleanup();
        return 1;
    }
    int listener_address_size = sizeof(listener_address);
    if (getsockname(loopback_listener, reinterpret_cast<sockaddr*>(&listener_address),
                    &listener_address_size) == SOCKET_ERROR) {
        std::wcerr << L"getsockname falhou. Código Winsock: "
                   << WSAGetLastError() << L"\n";
        cleanup();
        return 1;
    }
    const std::wstring listener_port =
        std::to_wstring(ntohs(listener_address.sin_port));

    wchar_t executable_buffer[MAX_PATH] = {};
    const DWORD executable_length =
        GetModuleFileNameW(nullptr, executable_buffer, MAX_PATH);
    if (executable_length == 0 || executable_length >= MAX_PATH) {
        print_error(L"GetModuleFileNameW");
        cleanup();
        return 1;
    }

    const std::wstring executable(executable_buffer);
    std::wstring command_line =
        L"\"" + executable + L"\" --try-access \"" + workspace_path +
        L"\" \"" + read_canary_path + L"\" \"" + write_canary_path +
        L"\" \"" + delete_canary_path + L"\" \"" + unapproved_file_path + L"\" " + listener_port;

    SECURITY_CAPABILITIES security_capabilities{};
    security_capabilities.AppContainerSid = appcontainer_sid;

    SIZE_T attribute_bytes = 0;
    SetLastError(ERROR_SUCCESS);
    const BOOL size_query_result =
        InitializeProcThreadAttributeList(nullptr, 1, 0, &attribute_bytes);
    const DWORD size_query_error = GetLastError();
    if (size_query_result || size_query_error != ERROR_INSUFFICIENT_BUFFER ||
        attribute_bytes == 0) {
        print_error(L"Consulta do tamanho de PROC_THREAD_ATTRIBUTE_LIST",
                    size_query_error);
        cleanup();
        return 1;
    }

    std::vector<BYTE> attribute_storage(attribute_bytes);
    auto* attributes = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(
        attribute_storage.data()
    );
    if (!InitializeProcThreadAttributeList(attributes, 1, 0, &attribute_bytes)) {
        print_error(L"InitializeProcThreadAttributeList");
        cleanup();
        return 1;
    }

    const BOOL attribute_ok = UpdateProcThreadAttribute(
        attributes, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
        &security_capabilities, sizeof(security_capabilities), nullptr, nullptr
    );
    if (!attribute_ok) {
        print_error(L"UpdateProcThreadAttribute");
        DeleteProcThreadAttributeList(attributes);
        cleanup();
        return 1;
    }

    Handle job(CreateJobObjectW(nullptr, nullptr));
    if (!job) {
        print_error(L"CreateJobObjectW");
        DeleteProcThreadAttributeList(attributes);
        cleanup();
        return 1;
    }

    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags =
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
        JOB_OBJECT_LIMIT_ACTIVE_PROCESS |
        JOB_OBJECT_LIMIT_PROCESS_MEMORY;
    limits.BasicLimitInformation.ActiveProcessLimit = 16;
    limits.ProcessMemoryLimit = 512ull * 1024ull * 1024ull;

    if (!SetInformationJobObject(
            job.get(), JobObjectExtendedLimitInformation,
            &limits, sizeof(limits))) {
        print_error(L"SetInformationJobObject");
        DeleteProcThreadAttributeList(attributes);
        cleanup();
        return 1;
    }

    std::vector<wchar_t> sanitized_environment;
    if (!create_sanitized_environment(sanitized_environment)) {
        DeleteProcThreadAttributeList(attributes);
        cleanup();
        return 1;
    }

    STARTUPINFOEXW startup{};
    startup.StartupInfo.cb = sizeof(startup);
    startup.lpAttributeList = attributes;
    PROCESS_INFORMATION process_info{};

    const BOOL created = CreateProcessW(
        executable.c_str(), command_line.data(), nullptr, nullptr, FALSE,
        CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT,
        sanitized_environment.data(), workspace_path.c_str(),
        &startup.StartupInfo, &process_info
    );
    DeleteProcThreadAttributeList(attributes);
    if (!created) {
        print_error(L"CreateProcessW (filho AppContainer)");
        cleanup();
        return 1;
    }

    Handle process(process_info.hProcess);
    Handle thread(process_info.hThread);
    Handle token;
    bool process_in_job = false;

    auto stop_process_and_cleanup = [&](DWORD exit_code) {
        if (process_in_job) {
            if (!TerminateJobObject(job.get(), exit_code)) {
                print_error(L"TerminateJobObject");
                if (!TerminateProcess(process.get(), exit_code)) {
                    print_error(L"TerminateProcess (fallback)");
                }
            }
        } else if (!TerminateProcess(process.get(), exit_code)) {
            print_error(L"TerminateProcess");
        }

        DWORD wait_result = WaitForSingleObject(process.get(), 5'000);
        if (wait_result != WAIT_OBJECT_0) {
            if (wait_result == WAIT_FAILED) print_error(L"WaitForSingleObject (cleanup)");
            job = Handle{};
            wait_result = WaitForSingleObject(process.get(), 5'000);
        }

        const bool process_stopped = wait_result == WAIT_OBJECT_0;
        token = Handle{};
        thread = Handle{};
        process = Handle{};
        job = Handle{};
        if (process_stopped) cleanup();
        else std::wcerr << L"Processo ainda ativo; perfil e canário preservados para evitar corrida.\n";
    };

    HANDLE raw_token = nullptr;
    if (!OpenProcessToken(process.get(), TOKEN_QUERY, &raw_token)) {
        print_error(L"OpenProcessToken");
        stop_process_and_cleanup(1);
        return 1;
    }
    token = Handle(raw_token);

    DWORD is_appcontainer = 0;
    DWORD returned = 0;
    if (!GetTokenInformation(token.get(), TokenIsAppContainer,
                             &is_appcontainer, sizeof(is_appcontainer), &returned)) {
        print_error(L"GetTokenInformation(TokenIsAppContainer)");
        stop_process_and_cleanup(1);
        return 1;
    }
    if (is_appcontainer != 1) {
        std::wcerr << L"Falha: token não está marcado como AppContainer.\n";
        stop_process_and_cleanup(1);
        return 1;
    }

    if (!AssignProcessToJobObject(job.get(), process.get())) {
        print_error(L"AssignProcessToJobObject");
        stop_process_and_cleanup(1);
        return 1;
    }
    process_in_job = true;

    // Confirma que o listener local realmente aceita conexões antes do teste isolado.
    SOCKET self_test = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (self_test == INVALID_SOCKET ||
        connect(self_test, reinterpret_cast<const sockaddr*>(&listener_address),
                sizeof(listener_address)) == SOCKET_ERROR) {
        std::wcerr << L"Pré-teste do listener TCP falhou; teste de rede inválido. Código Winsock: "
                   << WSAGetLastError() << L"\n";
        if (self_test != INVALID_SOCKET) closesocket(self_test);
        stop_process_and_cleanup(1);
        return 1;
    }
    SOCKET accepted_self_test = accept(loopback_listener, nullptr, nullptr);
    closesocket(self_test);
    if (accepted_self_test == INVALID_SOCKET) {
        std::wcerr << L"Listener não aceitou a conexão de pré-teste; teste inválido. Código Winsock: "
                   << WSAGetLastError() << L"\n";
        stop_process_and_cleanup(1);
        return 1;
    }
    closesocket(accepted_self_test);

    std::wcout << L"Token AppContainer confirmado; testes de arquivos e rede iniciados.\n";
    if (ResumeThread(thread.get()) == static_cast<DWORD>(-1)) {
        print_error(L"ResumeThread");
        stop_process_and_cleanup(1);
        return 1;
    }

    const DWORD wait_result = WaitForSingleObject(process.get(), 15'000);
    if (wait_result == WAIT_TIMEOUT) {
        std::wcerr << L"Timeout nos testes de acesso aos arquivos.\n";
        stop_process_and_cleanup(ERROR_TIMEOUT);
        return 2;
    }
    if (wait_result != WAIT_OBJECT_0) {
        print_error(L"WaitForSingleObject");
        stop_process_and_cleanup(1);
        return 1;
    }

    DWORD exit_code = 1;
    if (!GetExitCodeProcess(process.get(), &exit_code)) {
        print_error(L"GetExitCodeProcess");
        stop_process_and_cleanup(1);
        return 1;
    }

    bool loopback_connection_received = false;
    if (exit_code == 20) {
        fd_set readable;
        FD_ZERO(&readable);
        FD_SET(loopback_listener, &readable);
        timeval observation_window{};
        observation_window.tv_sec = 1;
        const int listener_result = select(0, &readable, nullptr, nullptr, &observation_window);
        if (listener_result == SOCKET_ERROR) {
            std::wcerr << L"Falha ao verificar o listener após o teste. Código Winsock: "
                       << WSAGetLastError() << L"\n";
            exit_code = 73;
        } else if (listener_result > 0) {
            SOCKET unexpected_connection = accept(loopback_listener, nullptr, nullptr);
            if (unexpected_connection != INVALID_SOCKET) closesocket(unexpected_connection);
            loopback_connection_received = true;
            exit_code = 74;
        }
    }

    token = Handle{};
    thread = Handle{};
    process = Handle{};
    job = Handle{};
    cleanup();

    if (loopback_connection_received) {
        std::wcerr << L"FALHA: o listener recebeu uma conexão do AppContainer.\n";
        return 1;
    }
    if (exit_code == 0) {
        std::wcerr << L"FALHA DE ISOLAMENTO: AppContainer conseguiu abrir o canário externo.\n";
        return 1;
    }
    if (exit_code != 20) {
        std::wcerr << L"FALHA NO TESTE: resultado inesperado do processo filho (código "
                   << exit_code << L"); isso não comprova bloqueio de acesso.\n";
        return 1;
    }
    std::wcout << L"SUCESSO PARCIAL: leitura, escrita e exclusão fora do workspace receberam "
               << L"ERROR_ACCESS_DENIED; o listener TCP local validado não recebeu conexão do AppContainer.\n";
    std::wcout << L"Este teste cobre operações em arquivos temporários e uma tentativa TCP IPv4 para loopback; "
               << L"não comprova bloqueio de todos os destinos, protocolos, DNS ou IPC.\n";
    return 0;
}
