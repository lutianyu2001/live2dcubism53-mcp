// SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
// SPDX-License-Identifier: Apache-2.0
package cubism53.mcp;

import java.nio.file.Path;

/** POSIX systems have no handle that keeps a directory from being renamed; the caller's link check stands alone. */
final class NativeBridgeDirectoryLock {
    private NativeBridgeDirectoryLock() { }

    static AutoCloseable hold(Path directory) {
        return null;
    }

    static boolean isMountPoint(java.nio.file.FileSystemException error) {
        return false;
    }
}
