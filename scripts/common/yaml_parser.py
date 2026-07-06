"""
Module de logging unifié pour toutes les tâches DAI Release.
Fonctionne en contexte Jython (DAI Release) et CPython (tests).
"""

import sys
import datetime


class Logger:
    """Logger compatible Digital.ai Release et standalone."""

    ICONS = {
        'info': 'ℹ️',
        'success': '✅',
        'warning': '⚠️',
        'error': '❌',
        'deploy': '🚀',
        'package': '📦',
        'config': '⚙️',
        'wait': '⏳',
        'health': '🏥',
        'report': '📋',
        'git': '📂',
        'tag': '🏷️',
        'user': '👤',
        'lock': '🔐',
        'rollback': '⏪',
        'skip': '⏭️',
        'sync': '🔄',
        'link': '🔗',
        'check': '🔍',
        'notification': '🔔',
        'separator': '─' * 60,
        'double_separator': '═' * 60
    }

    def __init__(self, context_name="DAI-Release"):
        self.context = context_name
        self.logs = []

    def _log(self, level, icon_key, message, *args):
        icon = self.ICONS.get(icon_key, '')
        if args:
            message = message.format(*args)
        
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted = "[{}] {} {}".format(timestamp, icon, message)
        
        self.logs.append({'level': level, 'message': formatted})
        print(formatted)
        sys.stdout.flush()

    def info(self, message, *args):
        self._log('INFO', 'info', message, *args)

    def success(self, message, *args):
        self._log('INFO', 'success', message, *args)

    def warning(self, message, *args):
        self._log('WARN', 'warning', message, *args)

    def error(self, message, *args):
        self._log('ERROR', 'error', message, *args)

    def deploy(self, message, *args):
        self._log('INFO', 'deploy', message, *args)

    def section(self, title):
        print(self.ICONS['double_separator'])
        print("{} {}".format(self.ICONS.get('config', ''), title))
        print(self.ICONS['double_separator'])

    def subsection(self, title):
        print(self.ICONS['separator'])
        print("  {}".format(title))
        print(self.ICONS['separator'])

    def table_header(self, *columns, **kwargs):
        widths = kwargs.get('widths', [20] * len(columns))
        header = ""
        for col, width in zip(columns, widths):
            header += str(col).ljust(width)
        print(header)
        print("-" * sum(widths))

    def table_row(self, *values, **kwargs):
        widths = kwargs.get('widths', [20] * len(values))
        row = ""
        for val, width in zip(values, widths):
            row += str(val).ljust(width)
        print(row)

    def get_logs(self):
        return self.logs