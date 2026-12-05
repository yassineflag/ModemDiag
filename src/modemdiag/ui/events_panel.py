"""Local timeline of network observations and complete AT reports."""
import csv
from datetime import datetime
import re

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel,
                             QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from modemdiag.core.at_parser import complete_lines
from modemdiag.core.network_status import REGISTRATION, SIGNALLING_MODES, NOT_REPORTED, ims_capabilities


_DOMAINS = {"+CREG": "CS", "+CGREG": "PS", "+CEREG": "LTE", "+C5GREG": "5G"}


def describe_report(line):
    tag, sep, data = line.partition(":")
    if not sep:
        return None
    data = data.strip()
    if not data or data.startswith("("):  # Capability queries return ranges.
        return None
    if tag in _DOMAINS:
        # Read responses start with two unquoted integers. A notification's
        # second field, when present, is the quoted area code or an empty field.
        read = bool(re.match(r"^\d+\s*,\s*\d+\s*(?:,|$)", data))
        try:
            fields = next(csv.reader([data], skipinitialspace=True))
            status = int(fields[int(read)])
        except (ValueError, IndexError, csv.Error):
            return None
        summary = f"{_DOMAINS[tag]} · {REGISTRATION.get(status, f'Status {status}')}"
        cause_index = int(read) + (7 if tag == "+C5GREG" else 5)
        if tag == "+CGREG":
            cause_index += 1  # Routing area code follows access technology.
        if status == 3 and len(fields) > cause_index and fields[cause_index].isdigit():
            summary += f" · reject cause {fields[cause_index]}"
        return ("AT read" if read else "Notification", summary)
    if tag == "+CGEV":
        return "Notification", f"Packet service · {data}"
    if tag == "+CSCON":
        mode = SIGNALLING_MODES.get(int(data)) if data in ("0", "1") else None
        return "AT report", f"Signalling connection · {mode or data}"
    if tag in ("+CIREG", "+CIREGU"):
        fields = data.split(",")
        index = int(tag == "+CIREG")
        state = {"0": "Not registered", "1": "Registered"}.get(fields[index].strip()) if len(fields) > index else None
        capabilities = ims_capabilities(fields[index + 1].strip()) if len(fields) > index + 1 else NOT_REPORTED
        summary = f"IMS · {state}" if state else "IMS registration"
        if state == "Registered" and capabilities != NOT_REPORTED:
            summary += f" · {capabilities}"
        return ("Notification" if tag == "+CIREGU" else "AT read"), summary
    if tag == "+CEER":
        return "AT read", f"Last failure report · {data}"
    if tag in ("+CME ERROR", "+CMS ERROR"):
        return "Command error", data
    return None


class EventsPanel(QWidget):
    last_failure_requested = pyqtSignal()
    LIMIT = 500

    def __init__(self):
        super().__init__()
        self._partial = ""
        self._discard_partial = False
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        self.status = QLabel("Connect a modem to see events.")
        self.status.setWordWrap(True)
        header.addWidget(self.status, 1)
        self.last_failure = QPushButton("Read last failure")
        self.last_failure.clicked.connect(self.last_failure_requested)
        self.last_failure.setEnabled(False)
        header.addWidget(self.last_failure)
        clear = QPushButton("Clear events")
        self.table = QTableWidget(0, 4)
        clear.clicked.connect(lambda: self.table.setRowCount(0))
        header.addWidget(clear)
        layout.addLayout(header)
        self.table.setHorizontalHeaderLabels(["Time", "Source", "Event", "Modem response"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        columns = self.table.horizontalHeader()
        for col in (0, 1, 2):
            columns.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        columns.setStretchLastSection(True)
        layout.addWidget(self.table)

    def set_connected(self, connected):
        self.last_failure.setEnabled(connected)
        self._partial = ""
        self._discard_partial = False
        if connected:
            self.table.setRowCount(0)
            self.status.setText("Listening on the AT port · latest 500 events")
        else:
            self.status.setText("Disconnected · events remain available until the next connection")

    def feed(self, data):
        complete, partial = complete_lines(self._partial + data)
        lines = re.split(r"[\r\n]+", complete) if complete else []
        if self._discard_partial and lines:
            lines = lines[1:]
            self._discard_partial = False
        self._discard_partial |= len(partial) > 8192
        self._partial = "" if self._discard_partial else partial
        for line in lines:
            line = line.strip()
            if len(line) > 8192:
                continue
            report = describe_report(line)
            if report:
                self.add_event(datetime.now().astimezone(), *report, line)

    def add_event(self, at, source, summary, raw=""):
        bar = self.table.verticalScrollBar()
        follow = bar.value() == bar.maximum()
        if self.table.rowCount() >= self.LIMIT:
            self.table.removeRow(0)
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, value in enumerate((at.strftime("%H:%M:%S.%f")[:-3], source, summary, raw)):
            item = QTableWidgetItem(value)
            item.setToolTip(value)
            self.table.setItem(row, col, item)
        if follow:
            self.table.scrollToBottom()
