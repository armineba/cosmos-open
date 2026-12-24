# -*- coding: utf-8 -*-
"""Cet ordinateur peut-il faire une preuve ?

Une preuve est un calcul que quelqu'un d'autre refait et retrouve à l'identique. Le bac à sable (cosmos/noyau/rust) n'a été éprouvé que sur des processeurs de PC (x86-64),
sous Windows et Linux ; jamais sous macOS, ni sur ARM. Là, un nombre pourrait différer sans que rien ne le dise : on n'y fait aucune preuve tant que personne ne l'a essayé.
Une machine ARM qui imite un PC compte comme ARM. Dans le doute, c'est non. Il n'y a pas de réglage pour passer outre.
"""
import platform
import sys

SYSTEME = sys.platform


def _numero_de_windows():
    """Le vrai processeur, même pour un programme de PC imité par un Windows ARM (0x8664 : x86-64), ou None."""
    try:
        import ctypes
        k = ctypes.WinDLL('kernel32')
        k.GetCurrentProcess.restype = ctypes.c_void_p
        imite, vrai = ctypes.c_ushort(), ctypes.c_ushort()
        return vrai.value if k.IsWow64Process2(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(imite), ctypes.byref(vrai)) else None
    except (OSError, AttributeError):                          # un Windows trop vieux pour le dire
        return None


def _dit_par_linux():
    try:
        with open('/proc/cpuinfo', encoding='utf-8', errors='replace') as f:
            return f.read(1 << 16)
    except OSError:
        return ''


def peut_prouver():
    if SYSTEME == 'win32':
        return _numero_de_windows() == 0x8664
    if SYSTEME == 'linux':                                     # imité sur un Mac : « VirtualApple », ou aucun « vendor_id »
        dit = _dit_par_linux()
        return platform.machine() in ('x86_64', 'amd64') and 'vendor_id' in dit and 'VirtualApple' not in dit
    return False
