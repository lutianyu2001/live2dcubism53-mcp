// SPDX-FileCopyrightText: Copyright (c) 2026 OranImp
// SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
// SPDX-License-Identifier: MIT AND Apache-2.0
// Modified by Tianyu (Sky) Lu in 2026: move the directory lock out of NativeBridgeAssets and handle Wine
package cubism53.mcp;

import com.sun.jna.NativeLibrary;
import com.sun.jna.platform.win32.Kernel32;
import com.sun.jna.platform.win32.WinBase;
import com.sun.jna.platform.win32.WinNT;
import java.io.IOException;
import java.nio.file.Path;

/** Windows directory handles held without FILE_SHARE_DELETE prevent replacement by a junction. */
final class NativeBridgeDirectoryLock {
    /** Wine exports wine_get_version from ntdll; Windows has no such function. */
    private static final boolean WINE = underWine();

    private NativeBridgeDirectoryLock() { }

    private static boolean underWine() {
        try {
            NativeLibrary.getInstance("ntdll").getFunction("wine_get_version");
            return true;
        } catch (UnsatisfiedLinkError error) {
            return false;
        }
    }

    /**
     * Wine marks a drive root and a mount point of the host as reparse points that hold no link, and the JVM's
     * query for the link fails with ERROR_NOT_A_REPARSE_POINT (0x1126). Such a folder is not a link.
     */
    static boolean isMountPoint(java.nio.file.FileSystemException error) {
        return WINE && String.valueOf(error.getReason()).contains("0x1126");
    }

    static AutoCloseable hold(Path directory) throws IOException {
        // The folders are on a POSIX file system there: an open handle does not keep one from being replaced.
        if (WINE) return null;
        var kernel = Kernel32.INSTANCE;
        var handle = kernel.CreateFile(directory.toString(), WinNT.FILE_LIST_DIRECTORY,
            WinNT.FILE_SHARE_READ | WinNT.FILE_SHARE_WRITE, null, WinNT.OPEN_EXISTING,
            WinNT.FILE_FLAG_BACKUP_SEMANTICS | WinNT.FILE_FLAG_OPEN_REPARSE_POINT, null);
        if (WinBase.INVALID_HANDLE_VALUE.equals(handle))
            throw new IOException("Cannot secure output directory " + directory + " (Win32 error " + kernel.GetLastError() + ")");
        return () -> kernel.CloseHandle(handle);
    }
}
