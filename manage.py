#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys

# Windows UTF-8 fix
if sys.platform == "win32":
    os.system("chcp 65001 > nul")

def main():
    """Run administrative tasks."""
    print("=== Django manage.py starting ===")
    print(f"Python: {sys.version}")
    print(f"Working dir: {os.getcwd()}")
    
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed?"
        ) from exc
    
    print(f"Command: {sys.argv}")
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()
