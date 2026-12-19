#pragma once

#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <spawn.h>
#include <string>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <crt_externs.h>
#endif

#include "global.h"

namespace ndscpp
{
// The host owns the receiver profile and the output service. Ask it to queue
// setup before connecting, never on transport retries caused by setup itself.
inline void RequestOutputReset(std::string target = "all")
{
    const char *hook = std::getenv("NDSCPP_OUTPUT_RESET_HOOK");
    if (!hook)
    {
        hook = "/etc/ndscpp/reset-output";
        if (access(hook, F_OK) != 0 && errno == ENOENT)
            return;
    }
    if (!*hook)
        return;
    if (*hook != '/')
    {
        logger->error("NDSCPP_OUTPUT_RESET_HOOK must be an absolute path");
        return;
    }

    // No shell or command line from the controller JSON or HTTP request.
    char *args[] = {const_cast<char *>(hook), target.data(), nullptr};
    pid_t pid;
#ifdef __APPLE__
    char **environment = *_NSGetEnviron();
#else
    char **environment = environ;
#endif
    const int error = posix_spawn(&pid, hook, nullptr, nullptr, args, environment);
    if (error != 0)
    {
        logger->error("Cannot start output reset hook {}: {}", hook, std::strerror(error));
        return;
    }

    int status;
    while (waitpid(pid, &status, 0) < 0)
    {
        if (errno == EINTR)
            continue;
        logger->error("Cannot wait for output reset hook {}: {}", hook, std::strerror(errno));
        return;
    }
    if (WIFSIGNALED(status))
        logger->error("Output reset hook {} for {} stopped by signal {}", hook, target, WTERMSIG(status));
    else if (WEXITSTATUS(status) != 0)
        logger->error("Output reset hook {} for {} exited with code {}", hook, target, WEXITSTATUS(status));
}
} // namespace ndscpp
