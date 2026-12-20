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
    // Este executável é somente uma prova de criação/identidade/Job Object.
    // Não recebe comandos arbitrários e não concede acesso ao workspace.
    const std::wstring profile_name =
        L"LZAI.Probe." + std::to_wstring(GetCurrentProcessId());
    PSID appcontainer_sid = nullptr;

    HRESULT profile_result = CreateAppContainerProfile(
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
        DeleteAppContainerProfile(profile_name.c_str());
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
    security_capabilities.CapabilityCount = 0;
    security_capabilities.Capabilities = nullptr;

    SIZE_T attribute_bytes = 0;
    InitializeProcThreadAttributeList(nullptr, 1, 0, &attribute_bytes);
    std::vector<BYTE> attribute_storage(attribute_bytes);
    auto* attributes = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(
        attribute_storage.data()
    );

    if (!InitializeProcThreadAttributeList(attributes, 1, 0, &attribute_bytes)) {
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
            job.get(), JobObjectExtendedLimitInformation, &limits, sizeof(limits))) {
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
    HANDLE raw_token = nullptr;
    if (!OpenProcessToken(process.get(), TOKEN_QUERY, &raw_token)) {
        print_error(L"OpenProcessToken");
        TerminateProcess(process.get(), 1);
        cleanup_profile();
        return 1;
    }
    token = Handle(raw_token);

    DWORD is_appcontainer = 0;
    DWORD returned = 0;
    if (!GetTokenInformation(
            token.get(), TokenIsAppContainer, &is_appcontainer,
            sizeof(is_appcontainer), &returned) || is_appcontainer != 1) {
        print_error(L"Validação TokenIsAppContainer", GetLastError());
        TerminateProcess(process.get(), 1);
        cleanup_profile();
        return 1;
    }

    if (!AssignProcessToJobObject(job.get(), process.get())) {
        print_error(L"AssignProcessToJobObject");
        TerminateProcess(process.get(), 1);
        cleanup_profile();
        return 1;
    }

    std::wcout << L"Token AppContainer confirmado. Processo suspenso associado ao Job Object.\n";
    if (ResumeThread(thread.get()) == static_cast<DWORD>(-1)) {
        print_error(L"ResumeThread");
        TerminateJobObject(job.get(), 1);
        cleanup_profile();
        return 1;
    }

    const DWORD wait_result = WaitForSingleObject(process.get(), 30'000);
    if (wait_result == WAIT_TIMEOUT) {
        std::wcerr << L"Timeout: encerrando o Job Object.\n";
        TerminateJobObject(job.get(), ERROR_TIMEOUT);
        WaitForSingleObject(process.get(), INFINITE);
        cleanup_profile();
        return 2;
    }
    if (wait_result != WAIT_OBJECT_0) {
        print_error(L"WaitForSingleObject");
        TerminateJobObject(job.get(), 1);
        cleanup_profile();
        return 1;
    }

    DWORD exit_code = 1;
    if (!GetExitCodeProcess(process.get(), &exit_code)) {
        print_error(L"GetExitCodeProcess");
        cleanup_profile();
        return 1;
    }

    cleanup_profile();
    std::wcout << L"Processo terminou com código " << exit_code << L".\n";
    return static_cast<int>(exit_code);
}
