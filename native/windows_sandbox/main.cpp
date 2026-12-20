#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <userenv.h>

#include <iostream>
#include <string>
#include <vector>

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

int wmain(int argc, wchar_t* argv[]) {
    // Cada operação retorna sucesso somente para ERROR_ACCESS_DENIED.
    if (argc == 5 && std::wstring(argv[1]) == L"--try-access") {
        Handle read_file(CreateFileW(
            argv[2], GENERIC_READ, FILE_SHARE_READ, nullptr,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr
        ));
        if (read_file) return 30;
        DWORD error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) {
            print_error(L"CreateFileW (leitura externa)", error);
            return 31;
        }
        Handle write_file(CreateFileW(
            argv[3], GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr
        ));
        if (write_file) return 40;
        error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) {
            print_error(L"CreateFileW (escrita externa)", error);
            return 41;
        }
        if (DeleteFileW(argv[4])) return 50;
        error = GetLastError();
        if (error != ERROR_ACCESS_DENIED) {
            print_error(L"DeleteFileW (exclusão externa)", error);
            return 51;
        }
        return 20;
    }

    // Este teste tenta ler, escrever e excluir arquivos temporários fora da área autorizada.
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

    std::wstring read_canary_path;
    std::wstring write_canary_path;
    std::wstring delete_canary_path;
    auto cleanup = [&]() {
        for (const auto& path : {read_canary_path, write_canary_path, delete_canary_path}) {
            if (!path.empty() && !DeleteFileW(path.c_str()) &&
                GetLastError() != ERROR_FILE_NOT_FOUND) {
                print_error(L"DeleteFileW (canário)");
            }
        }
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

    if (!create_external_canary(read_canary_path) ||
        !create_external_canary(write_canary_path) ||
        !create_external_canary(delete_canary_path)) {
        cleanup();
        return 1;
    }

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
        L"\"" + executable + L"\" --try-access \"" + read_canary_path +
        L"\" \"" + write_canary_path + L"\" \"" + delete_canary_path + L"\"";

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

    STARTUPINFOEXW startup{};
    startup.StartupInfo.cb = sizeof(startup);
    startup.lpAttributeList = attributes;
    PROCESS_INFORMATION process_info{};

    const BOOL created = CreateProcessW(
        executable.c_str(), command_line.data(), nullptr, nullptr, FALSE,
        CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT,
        nullptr, nullptr, &startup.StartupInfo, &process_info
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

    std::wcout << L"Token AppContainer confirmado; testes de leitura, escrita e exclusão iniciados.\n";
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

    token = Handle{};
    thread = Handle{};
    process = Handle{};
    job = Handle{};
    cleanup();

    if (exit_code == 0) {
        std::wcerr << L"FALHA DE ISOLAMENTO: AppContainer conseguiu abrir o canário externo.\n";
        return 1;
    }
    if (exit_code != 20) {
        std::wcerr << L"FALHA NO TESTE: resultado inesperado do processo filho (código "
                   << exit_code << L"); isso não comprova bloqueio de acesso.\n";
        return 1;
    }
    std::wcout << L"SUCESSO PARCIAL: leitura e escrita receberam ERROR_ACCESS_DENIED; "
               << L"DeleteFileW também foi negado.\n";
    std::wcout << L"Este teste cobre somente três operações em arquivos temporários fora da área autorizada.\n";
    return 0;
}
