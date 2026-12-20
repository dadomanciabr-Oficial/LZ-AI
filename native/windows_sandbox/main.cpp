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

} // namespace

int wmain() {
    // Prova de criação/identidade/Job Object; não executa código do usuário.
    const std::wstring profile_name =
        L"LZAI.Probe." + std::to_wstring(GetCurrentProcessId());
    PSID appcontainer_sid = nullptr;

    const HRESULT profile_result = CreateAppContainerProfile(
        profile_name.c_str(),
        L"LZ-AI AppContainer Probe",
        L"Perfil temporário usado para validar a criação de um processo AppContainer.",
        nullptr,
        0,
        &appcontainer_sid
    );

    if (FAILED(profile_result)) {
        const DWORD error = HRESULT_FACILITY(profile_result) == FACILITY_WIN32
            ? HRESULT_CODE(profile_result) : ERROR_GEN_FAILURE;
        print_error(L"CreateAppContainerProfile", error);
        return 1;
    }

    auto cleanup_profile = [&]() {
        if (!DeleteAppContainerProfile(profile_name.c_str())) {
            print_error(L"DeleteAppContainerProfile");
        }
        if (appcontainer_sid) {
            FreeSid(appcontainer_sid);
            appcontainer_sid = nullptr;
        }
    };

    wchar_t system_directory[MAX_PATH] = {};
    const UINT system_length = GetSystemDirectoryW(system_directory, MAX_PATH);
    if (system_length == 0 || system_length >= MAX_PATH) {
        print_error(L"GetSystemDirectoryW");
        cleanup_profile();
        return 1;
    }

    const std::wstring executable =
        std::wstring(system_directory) + L"\\whoami.exe";
    std::wstring command_line = L"\"" + executable + L"\"";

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
        cleanup_profile();
        return 1;
    }

    std::vector<BYTE> attribute_storage(attribute_bytes);
    auto* attributes = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(
        attribute_storage.data()
    );

    if (!InitializeProcThreadAttributeList(
            attributes, 1, 0, &attribute_bytes)) {
        print_error(L"InitializeProcThreadAttributeList");
        cleanup_profile();
        return 1;
    }

    const BOOL attribute_ok = UpdateProcThreadAttribute(
        attributes,
        0,
        PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
        &security_capabilities,
        sizeof(security_capabilities),
        nullptr,
        nullptr
    );
    if (!attribute_ok) {
        print_error(L"UpdateProcThreadAttribute");
        DeleteProcThreadAttributeList(attributes);
        cleanup_profile();
        return 1;
    }

    Handle job(CreateJobObjectW(nullptr, nullptr));
    if (!job) {
        print_error(L"CreateJobObjectW");
        DeleteProcThreadAttributeList(attributes);
        cleanup_profile();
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
        cleanup_profile();
        return 1;
    }

    STARTUPINFOEXW startup{};
    startup.StartupInfo.cb = sizeof(startup);
    startup.lpAttributeList = attributes;
    PROCESS_INFORMATION process_info{};

    const BOOL created = CreateProcessW(
        executable.c_str(),
        command_line.data(),
        nullptr,
        nullptr,
        FALSE,
        CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT,
        nullptr,
        nullptr,
        &startup.StartupInfo,
        &process_info
    );
    DeleteProcThreadAttributeList(attributes);

    if (!created) {
        print_error(L"CreateProcessW (AppContainer)");
        cleanup_profile();
        return 1;
    }

    Handle process(process_info.hProcess);
    Handle thread(process_info.hThread);
    Handle token;

    // Antes da associação, o processo ainda não pertence ao Job Object.
    // Só use TerminateJobObject depois de AssignProcessToJobObject ter sucesso.
    bool process_in_job = false;
    auto stop_process_and_cleanup = [&](DWORD exit_code) {
        if (process_in_job) {
            if (!TerminateJobObject(job.get(), exit_code)) {
                print_error(L"TerminateJobObject");
                // Fallback for the primary process if terminating the whole job fails.
                if (!TerminateProcess(process.get(), exit_code)) {
                    print_error(L"TerminateProcess (fallback)");
                }
            }
        } else if (!TerminateProcess(process.get(), exit_code)) {
            print_error(L"TerminateProcess");
        }

        DWORD wait_result = WaitForSingleObject(process.get(), 5'000);
        if (wait_result != WAIT_OBJECT_0) {
            if (wait_result == WAIT_FAILED) {
                print_error(L"WaitForSingleObject (cleanup)");
            } else {
                std::wcerr << L"Processo não encerrou no prazo de limpeza; fechando o Job Object.\\n";
            }

            // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE is a final cleanup safeguard.
            job = Handle{};
            wait_result = WaitForSingleObject(process.get(), 5'000);
        }

        const bool process_stopped = wait_result == WAIT_OBJECT_0;
        if (!process_stopped) {
            if (wait_result == WAIT_FAILED) {
                print_error(L"WaitForSingleObject (após fechar Job Object)");
            } else {
                std::wcerr << L"Processo ainda ativo após a tentativa de encerramento.\\n";
            }
        }

        token = Handle{};
        thread = Handle{};
        process = Handle{};
        job = Handle{};

        // Do not delete the profile while its process may still be alive.
        if (process_stopped) {
            cleanup_profile();
        }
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
    if (!GetTokenInformation(
            token.get(), TokenIsAppContainer, &is_appcontainer,
            sizeof(is_appcontainer), &returned)) {
        print_error(L"GetTokenInformation(TokenIsAppContainer)");
        stop_process_and_cleanup(1);
        return 1;
    }
    if (is_appcontainer != 1) {
        std::wcerr << L"Falha de validação: o token não está marcado como AppContainer.\n";
        stop_process_and_cleanup(1);
        return 1;
    }

    if (!AssignProcessToJobObject(job.get(), process.get())) {
        print_error(L"AssignProcessToJobObject");
        stop_process_and_cleanup(1);
        return 1;
    }
    process_in_job = true;

    std::wcout << L"Token AppContainer confirmado. Processo suspenso associado ao Job Object.\n";
    if (ResumeThread(thread.get()) == static_cast<DWORD>(-1)) {
        print_error(L"ResumeThread");
        stop_process_and_cleanup(1);
        return 1;
    }

    const DWORD wait_result = WaitForSingleObject(process.get(), 30'000);
    if (wait_result == WAIT_TIMEOUT) {
        std::wcerr << L"Timeout: encerrando o Job Object.\n";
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
    cleanup_profile();

    std::wcout << L"Processo terminou com código " << exit_code << L".\n";
    return static_cast<int>(exit_code);
}
