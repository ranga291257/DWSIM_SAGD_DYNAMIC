"""Machine-specific paths, in one place (audit R4). Each is read from an environment variable; the default is this
machine's layout, so nothing changes unless the variable is set.

  BS_SAGD_SOURCE      source project, read only          D:\\mfactor\\IntelX-onboarding\\BS_SAGD_WIN11
  BS_SAGD_SCRIPTED    delivered scripted historian, read only   D:\\data\\BS_SAGD_WIN11\\databricks
  DWSIM_MCP_DIR       DWSIM 10.3 binaries (dwsim-mcp)    D:\\Packages\\dwsim-mcp
  SAGD_CC             C compiler for CasADi code         gcc on PATH, then MSYS2_GCC below
  SAGD_MSYS2_GCC      fallback gcc                        C:/msys64/mingw64/bin/gcc.exe
"""
import os
from pathlib import Path

SOURCE_PROJECT = Path(os.environ.get("BS_SAGD_SOURCE", r"D:\mfactor\IntelX-onboarding\BS_SAGD_WIN11"))
SCRIPTED_HISTORIAN = Path(os.environ.get("BS_SAGD_SCRIPTED", r"D:\data\BS_SAGD_WIN11\databricks"))
DWSIM_MCP_DIR = Path(os.environ.get("DWSIM_MCP_DIR", r"D:\Packages\dwsim-mcp"))
CC = os.environ.get("SAGD_CC")
MSYS2_GCC = os.environ.get("SAGD_MSYS2_GCC", "C:/msys64/mingw64/bin/gcc.exe")
