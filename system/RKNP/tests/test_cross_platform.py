import os
import sys
import time
import socket
import struct
import tempfile
import platform
import py_compile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import test1  # noqa: E402


class TestCoreHelpers(unittest.TestCase):
    def test_syntax_compile(self):
        py_compile.compile(str(ROOT_DIR / "test1.py"), doraise=True)

    def test_fmt_size(self):
        self.assertEqual(test1.fmt_size(0), "0 Б")
        self.assertEqual(test1.fmt_size(512), "512 Б")
        self.assertEqual(test1.fmt_size(1024), "1.0 КБ")
        self.assertEqual(test1.fmt_size(1048576), "1.0 МБ")
        self.assertEqual(test1.fmt_size(1024 ** 3), "1.0 ГБ")

    def test_sanitize_filename(self):
        self.assertEqual(test1._sanitize_filename(b"report.pdf"), "report.pdf")
        self.assertEqual(test1._sanitize_filename(b"../../etc/passwd"), "passwd")
        self.assertEqual(test1._sanitize_filename(b"..\\..\\secret.txt"), "secret.txt")
        self.assertEqual(test1._sanitize_filename(b""), "received_file")
        self.assertEqual(test1._sanitize_filename(b".."), "received_file")
        self.assertEqual(test1._sanitize_filename("привет.txt".encode("utf-8")), "привет.txt")
        if platform.system() == "Windows":
            self.assertEqual(test1._sanitize_filename(b"a:b*c?.txt"), "a_b_c_.txt")
            self.assertEqual(test1._sanitize_filename(b"CON.txt"), "_CON.txt")

    def test_local_ips(self):
        ips = test1.local_ips()
        self.assertIsInstance(ips, list)
        self.assertGreaterEqual(len(ips), 1)
        for ip in ips:
            parts = ip.split(".")
            self.assertEqual(len(parts), 4)
            self.assertTrue(all(p.isdigit() and 0 <= int(p) <= 255 for p in parts))

    def test_recv_exact(self):
        s1, s2 = socket.socketpair() if hasattr(socket, "socketpair") else (None, None)
        if s1 is None:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            s1 = socket.create_connection(srv.getsockname(), timeout=2)
            s2, _ = srv.accept()
            srv.close()
        try:
            s1.sendall(b"hello ")
            s1.sendall(b"world")
            self.assertEqual(test1.recv_exact(s2, 11), b"hello world")
            s1.close()
            self.assertIsNone(test1.recv_exact(s2, 1))
        finally:
            try:
                s1.close()
            except Exception:
                pass
            s2.close()


class TestAppIntegration(unittest.TestCase):
    def test_ui_and_file_transfer_roundtrip(self):
        try:
            tk, ttk, filedialog, messagebox, root = test1._create_root()
        except Exception as exc:
            if platform.system() == "Linux" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                self.skipTest(f"Headless Linux without DISPLAY: {exc}")
            raise

        # Pick an ephemeral free port so parallel runs or an active instance never collide.
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
        probe.close()

        tmp_dir = tempfile.TemporaryDirectory()
        src_dir = Path(tmp_dir.name) / "src"
        dst_dir = Path(tmp_dir.name) / "dst"
        src_dir.mkdir()
        dst_dir.mkdir()

        payload = os.urandom(150_000) + b"END_MARKER"
        src_file = src_dir / "тест_файл.bin"
        src_file.write_bytes(payload)

        empty_file = src_dir / "empty.txt"
        empty_file.write_bytes(b"")

        info_events = []
        err_events = []

        class FakeMsgBox:
            @staticmethod
            def showinfo(title, msg):
                info_events.append((title, msg))

            @staticmethod
            def showerror(title, msg):
                err_events.append((title, msg))

            @staticmethod
            def showwarning(title, msg):
                err_events.append((title, msg))

        def drive_ui():
            # Step 1: Wait until server starts on port.
            def step_check_server(attempt=0):
                if attempt > 40:
                    err_events.append(("timeout", "Server did not start"))
                    root.quit()
                    return
                try:
                    with socket.create_connection(("127.0.0.1", free_port), timeout=0.2):
                        pass
                except Exception:
                    root.after(50, lambda: step_check_server(attempt + 1))
                    return

                # Set destination directory in UI Entry and send first file.
                # Locate StringVars/widgets cleanly from widget tree.
                root.setvar_done = True
                # Walk widgets to set save_dir, client_ip, client_file and click Send.
                entries = []
                buttons = []

                def walk(w):
                    for ch in w.winfo_children():
                        cls = ch.winfo_class()
                        if cls == "TEntry":
                            entries.append(ch)
                        elif cls == "TButton":
                            buttons.append(ch)
                        walk(ch)

                walk(root)
                # entries[0] = save_dir_var, entries[1] = client_ip_var, entries[2] = client_file_var
                save_var_name = entries[0].cget("textvariable")
                ip_var_name = entries[1].cget("textvariable")
                file_var_name = entries[2].cget("textvariable")

                root.setvar(save_var_name, str(dst_dir))
                root.setvar(ip_var_name, "127.0.0.1")
                root.setvar(file_var_name, str(src_file))

                send_btn = [b for b in buttons if "Отправить" in str(b.cget("text"))][0]
                send_btn.invoke()
                root.after(50, lambda: wait_transfer(1, send_btn, file_var_name))

            def wait_transfer(stage, send_btn, file_var_name, ticks=0):
                if err_events:
                    root.quit()
                    return
                # Each transfer emits 2 showinfo dialogs: server received + client sent.
                if len(info_events) >= stage * 2:
                    if stage == 1:
                        # Send duplicate of the same filename to verify auto-renaming " (1)".
                        send_btn.invoke()
                        root.after(50, lambda: wait_transfer(2, send_btn, file_var_name))
                        return
                    elif stage == 2:
                        # Send 0-byte file.
                        root.setvar(file_var_name, str(empty_file))
                        send_btn.invoke()
                        root.after(50, lambda: wait_transfer(3, send_btn, file_var_name))
                        return
                    else:
                        # All 3 transfers completed; trigger WM_DELETE_WINDOW handler.
                        root.after(50, lambda: (root.event_generate("<Destroy>"), root.quit()))
                        return
                if ticks > 100:
                    err_events.append(("timeout", f"Transfer stage {stage} timed out; infos={info_events}"))
                    root.quit()
                    return
                root.after(50, lambda: wait_transfer(stage, send_btn, file_var_name, ticks + 1))

            root.after(200, step_check_server)

        try:
            with mock.patch.object(test1, "DEFAULT_PORT", free_port), \
                 mock.patch.object(test1, "DISCOVERY_PORT", free_port + 1):
                root.after(10, drive_ui)
                # Ensure WM_DELETE_WINDOW stops server if invoked; also quit cleanly.
                orig_mainloop = root.mainloop

                def bounded_mainloop():
                    root.after(15000, root.quit)
                    orig_mainloop()

                with mock.patch.object(root, "mainloop", side_effect=bounded_mainloop):
                    test1.run_app(tk, ttk, filedialog, FakeMsgBox, root)

            self.assertEqual(err_events, [], f"Unexpected errors: {err_events}")
            self.assertGreaterEqual(len(info_events), 6, f"Expected 6 showinfo calls, got: {info_events}")

            received_1 = dst_dir / "тест_файл.bin"
            received_2 = dst_dir / "тест_файл (1).bin"
            received_3 = dst_dir / "empty.txt"

            self.assertTrue(received_1.exists(), "First file was not saved")
            self.assertTrue(received_2.exists(), "Duplicate file was not renamed with (1)")
            self.assertTrue(received_3.exists(), "Zero-byte file was not saved")
            self.assertEqual(received_1.read_bytes(), payload)
            self.assertEqual(received_2.read_bytes(), payload)
            self.assertEqual(received_3.read_bytes(), b"")
        finally:
            try:
                root.destroy()
            except Exception:
                pass
            tmp_dir.cleanup()


if __name__ == "__main__":
    unittest.main()
