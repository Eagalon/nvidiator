"""Real pywin32 win32file compatibility layer backed by Python os/shutil.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import os
import shutil

FILE_ATTRIBUTE_READONLY = 0x1
FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_ARCHIVE = 0x20
FILE_ATTRIBUTE_NORMAL = 0x80
INVALID_HANDLE_VALUE = -1


def GetFileAttributes(path):
	if not os.path.exists(path):
		return -1
	return FILE_ATTRIBUTE_DIRECTORY if os.path.isdir(path) else FILE_ATTRIBUTE_NORMAL


def CopyFile(src, dst, failIfExists=False):
	if failIfExists and os.path.exists(dst):
		raise FileExistsError(dst)
	shutil.copy2(src, dst)


def MoveFile(src, dst):
	shutil.move(src, dst)


def DeleteFile(path):
	os.remove(path)
