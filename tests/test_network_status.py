import unittest

from modemdiag.core.network_status import (
    NOT_REPORTED, overview_steps, parse_snapshot,
)


def result(command, response, success=True):
    return {"command": command, "response": response, "success": success}


class NetworkStatusTests(unittest.TestCase):
    def test_standard_snapshot_keeps_registration_domains_separate(self):
        snapshot = parse_snapshot([
            result("AT+CGMI", "Fibocom\nOK"),
            result("AT+CGMM", "FM160\nOK"),
            result("AT+COPS?", '+COPS: 0,0,"Example, Mobile",7\nOK'),
            result("AT+CPIN?", "+CPIN: READY\nOK"),
            result("AT+CSQ", "+CSQ: 23,99\nOK"),
            result("AT+CESQ", "+CESQ: 99,99,255,255,20,60\nOK"),
            result("AT+CREG?", "+CREG: 0,0\nOK"),
            result("AT+CGREG?", "+CGREG: 0,0\nOK"),
            result("AT+CEREG?", '+CEREG: 2,5,"1234","00123456",7\nOK'),
            result("AT+C5GREG?", "ERROR", False),
            result("AT+CGATT?", "+CGATT: 1\nOK"),
            result("AT+CIREG?", "+CIREG: 2,1,1\nOK"),
        ])
        self.assertEqual(snapshot.vendor, "Fibocom")
        self.assertEqual(snapshot.operator, "Example, Mobile")
        self.assertEqual(snapshot.technology, "LTE")
        self.assertEqual(snapshot.sim, "READY")
        self.assertEqual(snapshot.attached, "Attached")
        self.assertEqual(snapshot.registrations["IMS"], "Registered")
        self.assertEqual(snapshot.registrations["CS"], "Not registered")
        self.assertEqual(snapshot.registrations["PS"], "Not registered")
        self.assertEqual(snapshot.registrations["EPS / LTE"], "Registered · roaming")
        self.assertEqual(snapshot.registrations["5GS"], NOT_REPORTED)
        self.assertEqual(snapshot.signals["RSSI"].value, -67)
        self.assertEqual(snapshot.signals["RSRP"].value, -80.5)
        self.assertEqual(snapshot.signals["RSRQ"].value, -9.75)
        self.assertEqual(snapshot.cells[0].cell_id, "00123456")
        self.assertEqual(snapshot.cells[0].area, "1234")
        self.assertEqual(snapshot.unavailable, ["AT+C5GREG?"])

    def test_numeric_operator_codes_keep_leading_zeros_and_are_not_invented_names(self):
        snapshot = parse_snapshot([result("AT+COPS?", '+COPS: 0,2,"00101",9\nOK')])
        self.assertEqual(snapshot.operator, "PLMN 00101")
        self.assertEqual(snapshot.technology, "NB-IoT")

    def test_unavailable_and_malformed_responses_never_become_zero_signal_or_false_registration(self):
        for response in ("ERROR", "TIMEOUT", "+CSQ: 99,99\n+CESQ: 99,99,255,255,255,255\nOK",
                         "+CSQ: garbage\n+CESQ: 1,2\nOK", "+CSQ: -1,0\n+CESQ: 1,2,3,4,100,200\nOK"):
            with self.subTest(response=response):
                snapshot = parse_snapshot([result("AT+CSQ", response), result("AT+CESQ", response),
                                           result("AT+CIREG?", "ERROR", False)])
                self.assertIsNone(snapshot.signals["RSSI"].value)
                self.assertIsNone(snapshot.signals["RSRP"].value)
                self.assertIsNone(snapshot.signals["RSRQ"].value)
                self.assertEqual(snapshot.registrations["IMS"], NOT_REPORTED)

    def test_signal_limit_codes_are_displayed_as_bounds(self):
        for code, expected in ((0, "≤ -113 dBm"), (31, "≥ -51 dBm")):
            self.assertEqual(parse_snapshot([result("AT+CSQ", f"+CSQ: {code},99")]).signals["RSSI"].text, expected)
        for quality, power, expected_quality, expected_power in (
                (0, 0, "< -19.5 dB", "< -140 dBm"), (34, 97, "≥ -3 dB", "≥ -44 dBm")):
            snapshot = parse_snapshot([result("AT+CESQ", f"+CESQ: 99,99,255,255,{quality},{power}")])
            self.assertEqual(snapshot.signals["RSRQ"].text, expected_quality)
            self.assertEqual(snapshot.signals["RSRP"].text, expected_power)

    def test_registration_urcs_and_deregistered_old_cells_do_not_create_serving_cells(self):
        snapshot = parse_snapshot([
            result("AT+CEREG?", '+CEREG: 5,"1234","1234567",7\n+CEREG: 2,0,"1234","1234567",7\nOK'),
            result("AT+CIREG?", "+CIREG: 1\nOK"),
        ])
        self.assertEqual(snapshot.registrations["EPS / LTE"], "Not registered")
        self.assertEqual(snapshot.registrations["IMS"], NOT_REPORTED)
        self.assertEqual(snapshot.cells, [])

    def test_standard_identity_accepts_plain_and_prefixed_responses_without_vendor_selection(self):
        for manufacturer in ("Quectel", "Fibocom", "Other manufacturer"):
            for prefixed in (False, True):
                with self.subTest(manufacturer=manufacturer, prefixed=prefixed):
                    replies = []
                    for command, value in (("AT+CGMR", "1.2"), ("AT+CGMM", "Model X"),
                                           ("AT+CGMI", manufacturer)):
                        body = f'{command[2:]}: "{value}"' if prefixed else value
                        replies.append(result(command, f"{command}\n{body}\nOK"))
                    snapshot = parse_snapshot(replies)
                    self.assertEqual(snapshot.device, f"{manufacturer} · Model X · 1.2")
                    self.assertEqual(snapshot.vendor, manufacturer)

    def test_standard_registration_cells_cover_gsm_umts_lte_and_nr(self):
        for command, reply, technology, area, cell_id in (
                ("AT+CREG?", '+CREG: 2,1,"1234","5678",0', "GSM", "1234", "5678"),
                ("AT+CGREG?", '+CGREG: 2,5,"1234","1234567",2,"01"', "UMTS", "1234", "1234567"),
                ("AT+CEREG?", '+CEREG: 2,1,"1234","1234567",7', "LTE", "1234", "1234567"),
                ("AT+C5GREG?", '+C5GREG: 2,1,"123456","123456789",11', "5G NR", "123456", "123456789")):
            with self.subTest(command=command):
                snapshot = parse_snapshot([
                    result(command, reply + "\nOK"),
                    result("AT+COPS?", '+COPS: 0,2,"00101",' + ("11" if technology == "5G NR" else "7")),
                    result("AT+CESQ", "+CESQ: 99,99,255,255,20,60"),
                ])
                self.assertEqual(len(snapshot.cells), 1)
                cell = snapshot.cells[0]
                self.assertEqual((cell.role, cell.technology, cell.area, cell.cell_id, cell.plmn),
                                 ("Serving", technology, area, cell_id, "00101"))
                # Aggregate signal data must not become invented per-cell measurements.
                self.assertIsNone(cell.rsrp.value)
                self.assertEqual((cell.pci, cell.channel, cell.band), ("—", "—", "—"))
                self.assertEqual(cell.source, reply)

    def test_duplicate_registration_cells_are_merged(self):
        snapshot = parse_snapshot([
            result("AT+CREG?", '+CREG: 2,1,"1234","abc123",7'),
            result("AT+CEREG?", '+CEREG: 2,1,"1234","ABC123",7'),
            result("AT+C5GREG?", '+C5GREG: 2,1,"123456","ABC123",11'),
        ])
        self.assertEqual([(cell.technology, cell.cell_id) for cell in snapshot.cells],
                         [("LTE", "abc123"), ("5G NR", "ABC123")])

    def test_registration_without_location_does_not_invent_a_cell(self):
        for reply in ('+CEREG: 0,1', '+CEREG: 2,1,"",""', '+CEREG: 2,1,"1234","FFFFFFFF"'):
            with self.subTest(reply=reply):
                snapshot = parse_snapshot([result("AT+CEREG?", reply)])
                self.assertEqual(snapshot.registrations["EPS / LTE"], "Registered · home")
                self.assertEqual(snapshot.cells, [])

    def test_quectel_lte_nsa_and_neighbour_cell_layouts(self):
        snapshot = parse_snapshot([
            result('AT+QENG="servingcell"',
                   '+QENG: "servingcell","NOCONN"\n'
                   '+QENG: "LTE","FDD",001,01,1234567,123,1650,3,5,5,1234,-91,-10,-67,16,9,230,-\n'
                   '+QENG: "NR5G-NSA",001,01,747,-71,13,-11,627264,78,12,1\nOK'),
            result('AT+QENG="neighbourcell"',
                   '+QENG: "neighbourcell intra","LTE",1650,124,-12,-99,-70,0,37,7,16,6,44\n'
                   '+QENG: "neighbourcell inter","LTE",2850,-,-,-,-,-,0,0,30,6\nOK'),
            result("AT+CEREG?", '+CEREG: 2,1,"1234","1234567",7\nOK'),
        ])
        self.assertEqual(len(snapshot.cells), 3)  # duplicate registration and invalid PCI omitted
        self.assertEqual(snapshot.technology, "LTE + 5G NSA")
        lte, nr, neighbour = snapshot.cells
        self.assertEqual((lte.technology, lte.channel, lte.band, lte.area), ("LTE", "1650", "3", "1234"))
        self.assertEqual(lte.rsrp.value, -91)
        self.assertEqual(lte.sinr.value, 16)
        self.assertEqual((nr.technology, nr.pci, nr.band), ("5G NSA", "747", "78"))
        self.assertEqual(nr.rsrp.value, -71)
        self.assertEqual(neighbour.role, "Neighbour")
        self.assertEqual(neighbour.rsrp.value, -99)
        self.assertEqual(neighbour.rsrq.value, -12)
        self.assertEqual(neighbour.sinr.value, 0)
        self.assertEqual(neighbour.rssi.value, -70)
        self.assertEqual(lte.rssi.value, -67)

    def test_quectel_sa_layout_and_missing_values(self):
        snapshot = parse_snapshot([result('AT+QENG="servingcell"',
            '+QENG: "servingcell","NOCONN","NR5G-SA","TDD",001,01,9013B004,299,690E0F,633984,78,12,-107,-13,2,1,-\nOK')])
        cell = snapshot.cells[0]
        self.assertEqual((cell.technology, cell.cell_id, cell.area, cell.channel),
                         ("5G SA", "9013B004", "690E0F", "633984"))
        self.assertEqual((cell.rsrp.value, cell.rsrq.value, cell.sinr.value), (-107, -13, 2))
        empty = parse_snapshot([result('AT+QENG="servingcell"', '+QENG: "servingcell","SEARCH"\nOK')])
        self.assertEqual(empty.cells, [])

    def test_fibocom_fm350_encoded_measurements_and_unknown_layout(self):
        snapshot = parse_snapshot([
            result("AT+GTCCINFO?", "+GTCCINFO:\n"
                   "1,4,001,01,4660,1234567,1650,123,3,20,32,60,60,20\n"
                   "2,4,001,01,4660,7654321,1650,124,20,48,48,15\n"
                   "1,9,001,01,4660,1234568,627264,747,78,100,73,80,80,90\n"
                   "1,4,unknown,layout\nOK"),
        ])
        self.assertEqual(len(snapshot.cells), 3)
        lte, neighbour, nr = snapshot.cells
        self.assertEqual(lte.rsrp.value, -80.5)  # encoded, never displayed as +60 dBm
        self.assertEqual(lte.rsrq.value, -9.75)
        self.assertEqual(lte.sinr.value, 15.75)
        self.assertEqual(neighbour.rsrp.value, -92.5)
        self.assertEqual(nr.technology, "5G NR")
        self.assertEqual(nr.rsrp.value, -76.5)
        self.assertEqual(nr.rsrq.value, 1.75)

    def test_overview_queries_do_not_change_registration_reporting_or_operator_selection(self):
        commands = [step["command"] for step in overview_steps()]
        self.assertTrue(all("=" not in command for command in commands))
        self.assertNotIn("AT+COPS=?", commands)  # no slow operator scan
        self.assertIn("AT+CIREG?", commands)

    def test_data_contexts_merge_by_cid_and_separate_configuration_from_active_addresses(self):
        snapshot = parse_snapshot([
            result("AT+CGPADDR", '+CGPADDR: 2,"2001:db8::24"\n+CGPADDR: 1,"198.51.100.24","0.0.0.0"\n+CGPADDR: 3,"::"\nOK'),
            result("AT+CGACT?", "+CGACT: 1,1\n+CGACT: 2,0\nOK"),
            result("AT+CGDCONT?", '+CGDCONT: 2,"IPV6","ims.example","::"\n+CGDCONT: 1,"IPV4V6","internet.example","198.51.100.10"\n+CGDCONT: 3,"IP","","0.0.0.0"\nOK'),
            result("AT+CFUN?", "+CFUN: 4\nOK"),
        ])
        first, second, third = snapshot.contexts
        self.assertEqual((first.cid, first.apn, first.protocol, first.active), ("1", "internet.example", "IPV4V6", True))
        self.assertEqual(first.addresses, ["198.51.100.24"])
        self.assertFalse(second.active)
        self.assertEqual(second.addresses, ["2001:db8::24"])
        self.assertEqual(third.addresses, [])
        self.assertIsNone(third.active)
        self.assertEqual(snapshot.functionality, "Radio disabled")
        configured_only = parse_snapshot([result("AT+CGDCONT?", '+CGDCONT: 1,"IP","example","198.51.100.10"\nOK')])
        self.assertEqual(configured_only.contexts[0].addresses, [])

    def test_dynamic_contexts_distinguish_ims_local_addresses_and_servers(self):
        snapshot = parse_snapshot([
            result("AT+CGDCONT?", '+CGDCONT: 1,"IPV4V6","ims","0.0.0.0"'),
            result("AT+CGPADDR", '+CGPADDR: 1,"198.51.100.24"'),
            result("AT+CGCONTRDP", '+CGCONTRDP: 1,5,"ims","198.51.100.24.255.255.255.0","198.51.100.1","192.0.2.53","","192.0.2.60","",1\n'
                   '+CGCONTRDP: 1,5,"ims","2001:db8::24/64","","2001:db8::53","","2001:db8::60","",1'),
            result("AT+CGDSCONT?", '+CGDSCONT: 2,1,0,0'),
            result("AT+CGSCONTRDP", '+CGSCONTRDP: 2,1,6,0,0,1,7'),
            result("AT+CGEQOSRDP", '+CGEQOSRDP: 2,1,64,64,128,128'),
            result("AT+C5GQOSRDP", '+C5GQOSRDP: 1,9,,,,,1000,500'),
            result("AT+CSCON?", '+CSCON: 0,1'),
            result("AT+CIREG?", '+CIREG: 2,1,5'),
        ])
        primary, secondary = snapshot.contexts
        self.assertEqual(primary.addresses, ["198.51.100.24", "2001:db8::24"])
        self.assertEqual(primary.gateways, ["198.51.100.1"])
        self.assertEqual(primary.dns, ["192.0.2.53", "2001:db8::53"])
        self.assertEqual(primary.pcscf, ["192.0.2.60", "2001:db8::60"])
        self.assertEqual(primary.bearer_id, "5")
        self.assertTrue(primary.ims_signalling)
        self.assertIn("DL session AMBR 1000 kbit/s", primary.qos[0])
        self.assertEqual((secondary.parent_cid, secondary.bearer_id, secondary.active), ("1", "6", True))
        self.assertEqual(secondary.qos[0], "QFI 7")
        self.assertIn("QCI 1 · DL GBR 64 kbit/s", secondary.qos[1])
        self.assertEqual(snapshot.signalling, "Connected")
        self.assertEqual(snapshot.ims_capabilities, "Voice, SMS")

    def test_decimal_octet_ipv6_and_invalid_addresses(self):
        snapshot = parse_snapshot([result("AT+CGPADDR", '+CGPADDR: 1,"32.1.13.184.0.0.0.0.0.0.0.0.0.0.0.36","invalid"\nOK')])
        self.assertEqual(snapshot.contexts[0].addresses, ["2001:db8::24"])



if __name__ == "__main__":
    unittest.main()
