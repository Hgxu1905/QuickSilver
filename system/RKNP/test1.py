from __future__ import annotations

import os
import re
import sys
import time
import shutil
import socket
import struct
import platform
import threading
import traceback
import subprocess

DEFAULT_PORT = 5000
DISCOVERY_PORT = 5001
BUFFER_SIZE = 65536


def _clean_subprocess_env() -> dict[str, str] | None:
    if not (getattr(sys, "frozen", False) and platform.system() == "Linux"):
        return None
    env = os.environ.copy()
    orig = env.get("LD_LIBRARY_PATH_ORIG")
    if orig is None:
        env.pop("LD_LIBRARY_PATH", None)
    else:
        env["LD_LIBRARY_PATH"] = orig
    return env


def _fatal_error(message: str):
    print(f"[ОШИБКА] {message}", file=sys.stderr)
    system = platform.system()
    if system == "Windows":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "LAN File Transfer — Ошибка", 16)
        except Exception:
            pass
    elif system == "Darwin":
        try:
            safe_msg = message.replace("\\", "\\\\").replace('"', '\\"')
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    f'display dialog "{safe_msg}" with title "LAN File Transfer — Ошибка" buttons {{"OK"}} default button "OK" with icon stop',
                ],
                capture_output=True,
                timeout=10,
            )
        except Exception:
            pass
    elif system == "Linux" and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        try:
            clean_env = _clean_subprocess_env()
            if shutil.which("zenity"):
                subprocess.run(
                    ["zenity", "--error", "--title=LAN File Transfer — Ошибка", f"--text={message}"],
                    capture_output=True,
                    timeout=10,
                    env=clean_env,
                )
            elif shutil.which("kdialog"):
                subprocess.run(
                    ["kdialog", "--error", message, "--title", "LAN File Transfer — Ошибка"],
                    capture_output=True,
                    timeout=10,
                    env=clean_env,
                )
        except Exception:
            pass
    sys.exit(1)


def _create_root():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    root = tk.Tk()
    root.withdraw()
    return tk, ttk, filedialog, messagebox, root


def _run_install_cmd(cmd: list[str], use_sudo: bool = False):
    if use_sudo and hasattr(os, "geteuid") and os.geteuid() != 0 and shutil.which("sudo"):
        cmd = ["sudo", "-n", *cmd]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        details = (res.stderr or res.stdout or f"код возврата {res.returncode}").strip()
        raise RuntimeError(f"Команда {' '.join(cmd)} завершилась с ошибкой: {details}")


def _install_tk():
    system = platform.system()
    if system == "Linux":
        if shutil.which("apt-get"):
            _run_install_cmd(["apt-get", "update"], use_sudo=True)
            _run_install_cmd(["apt-get", "install", "-y", "python3-tk"], use_sudo=True)
        elif shutil.which("dnf"):
            _run_install_cmd(["dnf", "install", "-y", "python3-tkinter"], use_sudo=True)
        elif shutil.which("pacman"):
            _run_install_cmd(["pacman", "-S", "--noconfirm", "tk"], use_sudo=True)
        elif shutil.which("zypper"):
            _run_install_cmd(["zypper", "--non-interactive", "install", "python3-tk"], use_sudo=True)
        else:
            raise RuntimeError("Не найден пакетный менеджер (apt-get, dnf, pacman, zypper). Установите python3-tk вручную.")
    elif system == "Darwin":
        if not shutil.which("brew"):
            raise RuntimeError("Homebrew (brew) не найден. Установите python-tk через Homebrew или python.org.")
        ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        try:
            _run_install_cmd(["brew", "install", f"python-tk@{ver}"])
        except RuntimeError:
            _run_install_cmd(["brew", "install", "python-tk"])
    else:
        _run_install_cmd([sys.executable, "-m", "pip", "install", "--upgrade", "tk"])


def _find_working_mac_python() -> str | None:
    cur = os.path.realpath(sys.executable)
    for path in ("/opt/homebrew/bin/python3", "/usr/local/bin/python3", shutil.which("python3")):
        if not path or not os.path.exists(path) or os.path.realpath(path) == cur:
            continue
        chk = subprocess.run(
            [path, "-c", "import tkinter as t; r=t.Tk(); r.withdraw(); r.destroy()"],
            capture_output=True,
        )
        if chk.returncode == 0:
            return path
    return None


def ensure_tk():
    try:
        return _create_root()
    except Exception as first_err:
        if getattr(sys, "frozen", False):
            _fatal_error(f"Не удалось инициализировать встроенный интерфейс Tcl/Tk:\n{first_err}")
        if platform.system() == "Darwin":
            mac_py = _find_working_mac_python()
            if mac_py:
                os.execv(mac_py, [mac_py, *sys.argv])
        print(f"[ИНФО] Tkinter не готов ({first_err}). Пробую автоматическую установку...", file=sys.stderr)
        try:
            _install_tk()
            try:
                return _create_root()
            except Exception:
                if platform.system() == "Darwin":
                    mac_py = _find_working_mac_python()
                    if mac_py:
                        os.execv(mac_py, [mac_py, *sys.argv])
                raise
        except Exception as install_err:
            _fatal_error(
                f"Не удалось запустить Tkinter и выполнить автоустановку для {platform.system()}.\n"
                f"Исходная ошибка: {first_err}\nПричина сбоя установки: {install_err}"
            )


def fmt_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if size < 1024.0 or unit == "ТБ":
            return f"{int(size)} Б" if unit == "Б" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} ПБ"


def recv_exact(sock: socket.socket, count: int) -> bytes | None:
    buf = bytearray()
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def _sanitize_filename(raw_name: bytes) -> str:
    decoded = raw_name.decode("utf-8", errors="replace")
    # Strip both POSIX and Windows directory separators regardless of receiver OS.
    name = decoded.replace("\\", "/").split("/")[-1].strip("\x00")
    if platform.system() == "Windows":
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).rstrip(" .")
        stem = os.path.splitext(name)[0].upper()
        if stem in {"CON", "PRN", "AUX", "NUL"} or (len(stem) == 4 and stem[:3] in {"COM", "LPT"} and stem[3].isdigit()):
            name = f"_{name}"
    if name in {"", ".", ".."}:
        return "received_file"
    return name


def local_ips() -> list[str]:
    ips = []
    for host, port in (("192.168.1.255", 1), ("10.255.255.255", 1), ("172.16.255.255", 1), ("8.8.8.8", 80)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((host, port))
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass

    system = platform.system()
    if system == "Linux":
        linux_found = False
        try:
            out = subprocess.check_output(["ip", "-o", "-4", "addr", "show"], text=True, timeout=1)
            for m in re.finditer(r"inet\s+(\d+\.\d+\.\d+\.\d+)", out):
                ip = m.group(1)
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
            linux_found = True
        except Exception:
            pass
        if not linux_found:
            for cmd in (["hostname", "-I"], ["ifconfig"]):
                try:
                    out = subprocess.check_output(cmd, text=True, timeout=1)
                    for m in re.finditer(r"\b(\d+\.\d+\.\d+\.\d+)\b", out):
                        ip = m.group(1)
                        if not ip.startswith("127.") and not ip.startswith("255.") and ip not in ips:
                            ips.append(ip)
                    break
                except Exception:
                    pass
    elif system == "Darwin":
        try:
            out = subprocess.check_output(["ifconfig"], text=True, timeout=1)
            for m in re.finditer(r"\binet\s+(\d+\.\d+\.\d+\.\d+)", out):
                ip = m.group(1)
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
    elif system == "Windows":
        try:
            out = subprocess.check_output(
                ["ipconfig"],
                encoding="oem",
                errors="ignore",
                timeout=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            for m in re.finditer(r"IPv4[^\r\n:]*:\s*(\d+\.\d+\.\d+\.\d+)", out):
                ip = m.group(1)
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass

    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass

    return ips or ["127.0.0.1"]


def open_dir(path: str, messagebox):
    try:
        if path and not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
        system = platform.system()
        if system == "Windows":
            os.startfile(path)
        elif system == "Darwin":
            subprocess.Popen(["open", path], start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", path], start_new_session=True, env=_clean_subprocess_env())
    except Exception as exc:
        messagebox.showwarning("Внимание", f"Не удалось открыть папку: {exc}")


def run_app(tk, ttk, filedialog, messagebox, root):
    system = platform.system()
    ui_font = "Helvetica Neue" if system == "Darwin" else "Segoe UI"

    root.title("Локальная передача файлов (LAN File Transfer)")
    root.geometry("680x580")
    root.minsize(620, 520)

    style = ttk.Style()
    if system != "Darwin" and "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(".", font=(ui_font, 10))
    style.configure("TNotebook.Tab", font=(ui_font, 10, "bold"), padding=[16, 7])
    style.configure("TButton", padding=6)

    default_dir = os.path.expanduser("~/Downloads")
    if not os.path.isdir(default_dir):
        home_dir = os.path.expanduser("~")
        default_dir = home_dir if os.path.isdir(home_dir) else os.getcwd()

    peers_lock = threading.Lock()
    state = {"sock": None, "running": False, "sending": False, "my_ips": set(), "peers": {}, "save_dir": default_dir}
    save_dir_var = tk.StringVar(value=default_dir)
    save_dir_var.trace_add("write", lambda *_args: state.__setitem__("save_dir", save_dir_var.get().strip() or default_dir))
    client_ip_var = tk.StringVar()
    client_file_var = tk.StringVar()
    peer_choice_var = tk.StringVar()

    main_frame = ttk.Frame(root, padding=12)
    main_frame.pack(fill=tk.BOTH, expand=True)
    notebook = ttk.Notebook(main_frame)
    notebook.pack(fill=tk.BOTH, expand=True)

    srv_tab = ttk.Frame(notebook, padding=12)
    notebook.add(srv_tab, text="  📥 Сервер (Прием файлов)  ")

    net_box = ttk.LabelFrame(srv_tab, text=" Сетевые данные этого компьютера ", padding=10)
    net_box.pack(fill=tk.X, pady=(0, 8))
    ip_row = ttk.Frame(net_box)
    ip_row.pack(fill=tk.X)
    ttk.Label(ip_row, text="Ваш локальный IP:", font=(ui_font, 10, "bold")).pack(side=tk.LEFT)
    lbl_ip = ttk.Label(
        ip_row,
        text="Определение...",
        font=("Courier" if system == "Darwin" else "Consolas", 14, "bold"),
        foreground="#0052cc",
    )
    lbl_ip.pack(side=tk.LEFT, padx=(10, 15))
    lbl_extra_ips = ttk.Label(net_box, text="", foreground="#666", font=(ui_font, 9))
    lbl_extra_ips.pack(anchor=tk.W, pady=(5, 0))

    ctrl_box = ttk.LabelFrame(srv_tab, text=" Состояние сервера ", padding=10)
    ctrl_box.pack(fill=tk.X, pady=(0, 8))
    ctrl_row = ttk.Frame(ctrl_box)
    ctrl_row.pack(fill=tk.X)
    lbl_srv_status = ttk.Label(ctrl_row, text="🔴 Сервер остановлен", font=(ui_font, 10, "bold"), foreground="#d93025")
    lbl_srv_status.pack(side=tk.LEFT, padx=(0, 15))
    btn_toggle = ttk.Button(ctrl_row, text="Запустить сервер")
    btn_toggle.pack(side=tk.LEFT)
    ttk.Label(ctrl_row, text=f"(порт приема: {DEFAULT_PORT})", foreground="#555").pack(side=tk.LEFT, padx=(12, 0))

    dir_box = ttk.LabelFrame(srv_tab, text=" Папка для сохранения принятых файлов ", padding=10)
    dir_box.pack(fill=tk.X, pady=(0, 8))
    dir_row = ttk.Frame(dir_box)
    dir_row.pack(fill=tk.X)
    ttk.Entry(dir_row, textvariable=save_dir_var, font=(ui_font, 9)).pack(
        side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6)
    )

    srv_prog_box = ttk.LabelFrame(srv_tab, text=" Прогресс текущего приема ", padding=8)
    srv_prog_box.pack(fill=tk.X, pady=(0, 8))
    srv_prog = ttk.Progressbar(srv_prog_box, orient="horizontal", mode="determinate")
    srv_prog.pack(fill=tk.X, pady=(2, 4))
    lbl_srv_prog = ttk.Label(srv_prog_box, text="Ожидание входящих файлов...", foreground="#555")
    lbl_srv_prog.pack(anchor=tk.W)

    log_box = ttk.LabelFrame(srv_tab, text=" Журнал событий ", padding=8)
    log_box.pack(fill=tk.BOTH, expand=True)
    txt_log = tk.Text(
        log_box,
        height=6,
        state=tk.DISABLED,
        font=("Courier" if system == "Darwin" else "Consolas", 9),
        bg="#fcfcfc",
        relief=tk.SOLID,
        bd=1,
    )
    log_scroll = ttk.Scrollbar(log_box, orient="vertical", command=txt_log.yview)
    txt_log.configure(yscrollcommand=log_scroll.set)
    txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    log_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    cli_tab = ttk.Frame(notebook, padding=12)
    notebook.add(cli_tab, text="  📤 Клиент (Отправка файлов)  ")

    conn_box = ttk.LabelFrame(cli_tab, text=" Получатель в локальной сети ", padding=10)
    conn_box.pack(fill=tk.X, pady=(0, 10))
    ip_grid = ttk.Frame(conn_box)
    ip_grid.pack(fill=tk.X)
    ttk.Label(ip_grid, text="Найденные в сети:", font=(ui_font, 10, "bold")).grid(
        row=0, column=0, sticky=tk.W, pady=4
    )
    combo_peers = ttk.Combobox(ip_grid, textvariable=peer_choice_var, state="readonly", font=(ui_font, 10))
    combo_peers.grid(row=0, column=1, columnspan=2, sticky=tk.EW, padx=(8, 0), pady=4)
    ttk.Label(ip_grid, text="IP-адрес сервера:", font=(ui_font, 10, "bold")).grid(
        row=1, column=0, sticky=tk.W, pady=4
    )
    entry_ip = ttk.Entry(
        ip_grid,
        textvariable=client_ip_var,
        font=("Courier" if system == "Darwin" else "Consolas", 11),
    )
    entry_ip.grid(row=1, column=1, sticky=tk.EW, padx=(8, 10), pady=4)
    ttk.Label(ip_grid, text=f"Порт: {DEFAULT_PORT}", foreground="#666").grid(row=1, column=2, sticky=tk.W, padx=4)
    ip_grid.columnconfigure(1, weight=1)
    ttk.Label(
        conn_box,
        text="Соседние компьютеры с открытой программой находятся автоматически (либо введите IP вручную).",
        foreground="#666",
        font=(ui_font, 8),
    ).pack(anchor=tk.W, pady=(2, 0))

    file_box = ttk.LabelFrame(cli_tab, text=" Выбор файла ", padding=10)
    file_box.pack(fill=tk.X, pady=(0, 10))
    file_row = ttk.Frame(file_box)
    file_row.pack(fill=tk.X, pady=(0, 5))
    ttk.Entry(file_row, textvariable=client_file_var, font=(ui_font, 9), state="readonly").pack(
        side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
    )
    lbl_file_info = ttk.Label(file_box, text="Файл не выбран", foreground="#666")
    lbl_file_info.pack(anchor=tk.W)

    send_box = ttk.LabelFrame(cli_tab, text=" Отправка ", padding=12)
    send_box.pack(fill=tk.BOTH, expand=True)
    btn_send = ttk.Button(send_box, text="🚀 Отправить файл")
    btn_send.pack(fill=tk.X, pady=(0, 10))
    cli_prog = ttk.Progressbar(send_box, orient="horizontal", mode="determinate")
    cli_prog.pack(fill=tk.X, pady=(0, 6))
    lbl_cli_status = ttk.Label(send_box, text="Готов к отправке", font=(ui_font, 10))
    lbl_cli_status.pack(anchor=tk.W, pady=(0, 4))
    lbl_cli_speed = ttk.Label(send_box, text="", foreground="#666")
    lbl_cli_speed.pack(anchor=tk.W)

    def ui_call(fn):
        try:
            root.after(0, fn)
        except Exception:
            pass

    def log_msg(text: str):
        def _append():
            txt_log.config(state=tk.NORMAL)
            txt_log.insert(tk.END, f"{time.strftime('[%H:%M:%S] ')}{text}\n")
            txt_log.see(tk.END)
            txt_log.config(state=tk.DISABLED)

        ui_call(_append)

    def refresh_ips_async():
        def _work():
            ips = local_ips()
            state["my_ips"] = set(ips)
            ui_call(
                lambda: (
                    lbl_ip.config(text=ips[0]),
                    lbl_extra_ips.config(
                        text=f"Дополнительные адреса: {', '.join(ips[1:])}"
                        if len(ips) > 1
                        else "Используйте этот адрес на втором компьютере (или выберите из списка)."
                    ),
                )
            )

        threading.Thread(target=_work, daemon=True).start()

    def copy_ip():
        ip = lbl_ip.cget("text")
        if ip and ip != "Определение...":
            root.clipboard_clear()
            root.clipboard_append(ip)
            log_msg(f"[ИНФО] IP {ip} скопирован в буфер обмена.")

    def choose_save_dir():
        folder = filedialog.askdirectory(initialdir=save_dir_var.get(), title="Выберите папку для сохранения файлов")
        if folder:
            save_dir_var.set(folder)
            log_msg(f"[НАСТРОЙКА] Папка сохранения: {folder}")

    def update_peers_ui():
        now = time.time()
        with peers_lock:
            active = [(ip, info[0]) for ip, info in state["peers"].items() if now - info[1] < 8.0]
            state["peers"] = {ip: state["peers"][ip] for ip, _ in active}
        labels = [f"{name} ({ip})" for ip, name in sorted(active)]
        combo_peers["values"] = labels
        if labels and not client_ip_var.get().strip():
            peer_choice_var.set(labels[0])
            client_ip_var.set(sorted(active)[0][0])

    def on_peer_selected(_event=None):
        sel = peer_choice_var.get()
        m = re.search(r"\((\d+\.\d+\.\d+\.\d+)\)$", sel)
        if m:
            client_ip_var.set(m.group(1))

    def discovery_worker():
        hostname = socket.gethostname()
        recv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except Exception:
                pass
        try:
            recv_sock.bind(("", DISCOVERY_PORT))
            recv_sock.settimeout(1.0)
        except Exception:
            recv_sock.close()
            recv_sock = None

        send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        last_beacon = 0.0

        while True:
            now = time.time()
            if state["running"] and now - last_beacon >= 2.0:
                last_beacon = now
                msg = f"QS_PEER|{hostname}".encode("utf-8", errors="ignore")
                targets = ["255.255.255.255"]
                for my_ip in list(state["my_ips"]):
                    parts = my_ip.split(".")
                    if len(parts) == 4 and not my_ip.startswith("127."):
                        bcast = f"{parts[0]}.{parts[1]}.{parts[2]}.255"
                        if bcast not in targets:
                            targets.append(bcast)
                for target_ip in targets:
                    try:
                        send_sock.sendto(msg, (target_ip, DISCOVERY_PORT))
                    except Exception:
                        pass

            if recv_sock:
                try:
                    data, addr = recv_sock.recvfrom(512)
                    peer_ip = addr[0]
                    text = data.decode("utf-8", errors="ignore")
                    if text.startswith("QS_PEER|") and peer_ip not in state["my_ips"] and not peer_ip.startswith("127."):
                        peer_name = text.split("|", 1)[1] or peer_ip
                        with peers_lock:
                            state["peers"][peer_ip] = (peer_name, time.time())
                        ui_call(update_peers_ui)
                except socket.timeout:
                    ui_call(update_peers_ui)
                except Exception:
                    pass
            else:
                time.sleep(1.0)

    def handle_client(sock: socket.socket, addr: tuple):
        client_ip = addr[0]
        log_msg(f"[СОЕДИНЕНИЕ] Подключен клиент: {client_ip}")
        sock.settimeout(30.0)
        save_path = ""
        try:
            raw_len = recv_exact(sock, 2)
            if not raw_len:
                log_msg("[ВНИМАНИЕ] Клиент отключился до передачи метаданных.")
                return
            name_len = struct.unpack("!H", raw_len)[0]
            raw_name = recv_exact(sock, name_len)
            raw_size = recv_exact(sock, 8)
            if not raw_name or not raw_size:
                raise ConnectionError("Неполный заголовок файла")

            filename = _sanitize_filename(raw_name)
            filesize = struct.unpack("!Q", raw_size)[0]

            dest_dir = state["save_dir"] or default_dir
            os.makedirs(dest_dir, exist_ok=True)
            save_path = os.path.join(dest_dir, filename)
            base, ext = os.path.splitext(save_path)
            n = 1
            while os.path.exists(save_path):
                save_path = f"{base} ({n}){ext}"
                n += 1

            saved_name = os.path.basename(save_path)
            total_str = fmt_size(filesize)
            log_msg(f"[ПРИЕМ] Начат прием: {saved_name} ({total_str}) от {client_ip}")
            ui_call(
                lambda: (
                    srv_prog.config(value=0),
                    lbl_srv_prog.config(text=f"Прием: {saved_name} (0% из {total_str})"),
                )
            )

            received = 0
            last_ui = time.time()
            with open(save_path, "wb") as f:
                while received < filesize:
                    data = sock.recv(min(filesize - received, BUFFER_SIZE))
                    if not data:
                        raise ConnectionError("Соединение прервано во время передачи")
                    f.write(data)
                    received += len(data)
                    now = time.time()
                    if now - last_ui > 0.1 or received >= filesize:
                        last_ui = now
                        pct = int(received / filesize * 100) if filesize > 0 else 100
                        rec_str = fmt_size(received)
                        ui_call(
                            lambda p=pct, r=rec_str: (
                                srv_prog.config(value=p),
                                lbl_srv_prog.config(text=f"Прием: {saved_name} ({p}% - {r} из {total_str})"),
                            )
                        )

            sock.sendall(b"\x01")
            log_msg(f"[УСПЕХ] Файл сохранен: {save_path}")
            ui_call(
                lambda: (
                    srv_prog.config(value=100),
                    lbl_srv_prog.config(text=f"Файл успешно получен: {saved_name} ({total_str})"),
                    messagebox.showinfo(
                        "Файл получен",
                        f"Имя: {saved_name}\nРазмер: {total_str}\nОт: {client_ip}\n\n{save_path}",
                    ),
                )
            )
        except Exception as exc:
            log_msg(f"[ОШИБКА] Ошибка приема: {exc}")
            if save_path and os.path.exists(save_path):
                try:
                    os.remove(save_path)
                    log_msg("[ОЧИСТКА] Неполный файл удален.")
                except Exception:
                    pass
            ui_call(
                lambda msg=str(exc): (
                    srv_prog.config(value=0),
                    lbl_srv_prog.config(text=f"Ошибка приема: {msg}"),
                )
            )
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def server_loop():
        while state["running"]:
            sock = state["sock"]
            if not sock:
                break
            try:
                client_sock, client_addr = sock.accept()
                threading.Thread(target=handle_client, args=(client_sock, client_addr), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break
            except Exception as exc:
                if state["running"]:
                    log_msg(f"[СБОЙ] Ошибка listener: {exc}")
                break

    def start_server():
        if state["running"]:
            return
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", DEFAULT_PORT))
            sock.listen(5)
            sock.settimeout(0.5)
            state["sock"] = sock
            state["running"] = True
            lbl_srv_status.config(text="🟢 Сервер запущен и слушает сеть", foreground="#0b8043")
            btn_toggle.config(text="Остановить сервер")
            log_msg(f"[СТАРТ] Сервер слушает порт {DEFAULT_PORT}...")
            threading.Thread(target=server_loop, daemon=True).start()
        except Exception as exc:
            state["running"] = False
            lbl_srv_status.config(text="🔴 Ошибка запуска сервера", foreground="#d93025")
            btn_toggle.config(text="Запустить сервер")
            log_msg(f"[ОШИБКА] Не удалось запустить сервер: {exc}")
            messagebox.showerror("Ошибка сервера", f"Не удалось открыть порт {DEFAULT_PORT}:\n{exc}")

    def stop_server():
        state["running"] = False
        if state["sock"]:
            try:
                state["sock"].close()
            except Exception:
                pass
            state["sock"] = None
        lbl_srv_status.config(text="🔴 Сервер остановлен", foreground="#d93025")
        btn_toggle.config(text="Запустить сервер")
        srv_prog["value"] = 0
        lbl_srv_prog.config(text="Сервер остановлен.")
        log_msg("[СТОП] Сервер остановлен.")

    def browse_file():
        path = filedialog.askopenfilename(title="Выберите файл для отправки")
        if path:
            client_file_var.set(path)
            lbl_file_info.config(
                text=f"Выбран: {os.path.basename(path)} ({fmt_size(os.path.getsize(path))})",
                foreground="#000",
            )
            lbl_cli_status.config(text="Файл готов к отправке.", foreground="#000")

    def send_worker(server_ip: str, file_path: str):
        sock = None
        try:
            filesize = os.path.getsize(file_path)
            filename = os.path.basename(file_path)
            name_bytes = filename.encode("utf-8")
            if len(name_bytes) > 65535:
                raise ValueError("Имя файла длиннее 65535 байт")

            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(6.0)
            sock.connect((server_ip, DEFAULT_PORT))
            sock.settimeout(30.0)
            ui_call(lambda: lbl_cli_status.config(text=f"Соединение установлено. Отправка '{filename}'...", foreground="#0052cc"))

            sock.sendall(struct.pack("!H", len(name_bytes)) + name_bytes + struct.pack("!Q", filesize))

            sent = 0
            start_t = time.time()
            last_ui = start_t
            total_str = fmt_size(filesize)
            with open(file_path, "rb") as f:
                while sent < filesize:
                    chunk = f.read(BUFFER_SIZE)
                    if not chunk:
                        break
                    sock.sendall(chunk)
                    sent += len(chunk)
                    now = time.time()
                    if now - last_ui > 0.1 or sent >= filesize:
                        last_ui = now
                        speed = sent / 1048576 / max(now - start_t, 0.001)
                        pct = int(sent / filesize * 100) if filesize > 0 else 100
                        s_str = fmt_size(sent)
                        ui_call(
                            lambda p=pct, s=s_str, sp=speed: (
                                cli_prog.config(value=p),
                                lbl_cli_status.config(text=f"Отправка: {p}% ({s} из {total_str})", foreground="#0052cc"),
                                lbl_cli_speed.config(text=f"Скорость: {sp:.2f} МБ/с"),
                            )
                        )

            if recv_exact(sock, 1) != b"\x01":
                raise ConnectionError("Сервер не подтвердил запись файла!")

            elapsed = max(time.time() - start_t, 0.01)
            avg_speed = filesize / 1048576 / elapsed
            ui_call(
                lambda: (
                    cli_prog.config(value=100),
                    lbl_cli_status.config(text="Файл успешно отправлен и подтвержден сервером!", foreground="#0b8043"),
                    lbl_cli_speed.config(text=f"Передано {total_str} за {elapsed:.1f} сек ({avg_speed:.2f} МБ/с)"),
                    messagebox.showinfo(
                        "Успех",
                        f"Файл '{filename}' доставлен на {server_ip}!\nРазмер: {total_str}\nСкорость: {avg_speed:.2f} МБ/с",
                    ),
                )
            )
        except socket.timeout:
            ui_call(lambda: _show_send_err("Тайм-аут: сервер не ответил. Проверьте IP и запуск сервера."))
        except ConnectionRefusedError:
            ui_call(lambda: _show_send_err(f"Соединение отклонено ({server_ip}:{DEFAULT_PORT}). Проверьте сервер и брандмауэр."))
        except Exception as exc:
            ui_call(lambda m=f"Ошибка отправки: {exc}": _show_send_err(m))
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
            state["sending"] = False
            ui_call(lambda: btn_send.config(state=tk.NORMAL))

    def _show_send_err(msg: str):
        lbl_cli_status.config(text=msg, foreground="#d93025")
        lbl_cli_speed.config(text="")
        messagebox.showerror("Ошибка передачи", msg)

    def start_send():
        if state["sending"]:
            return
        ip = client_ip_var.get().strip()
        path = client_file_var.get().strip()
        parts = ip.split(".")
        if len(parts) != 4 or not all(p.isascii() and p.isdigit() and 0 <= int(p) <= 255 for p in parts):
            messagebox.showerror("Неверный IP", f"'{ip}' не является корректным IPv4-адресом (пример: 192.168.1.50).")
            entry_ip.focus_set()
            return
        if not path or not os.path.isfile(path):
            messagebox.showwarning("Предупреждение", "Выберите файл для отправки.")
            return
        state["sending"] = True
        btn_send.config(state=tk.DISABLED)
        cli_prog["value"] = 0
        lbl_cli_status.config(text="Подключение к серверу...", foreground="#0052cc")
        lbl_cli_speed.config(text="")
        threading.Thread(target=send_worker, args=(ip, path), daemon=True).start()

    ttk.Button(ip_row, text="📋 Скопировать IP", command=copy_ip).pack(side=tk.LEFT, padx=4)
    ttk.Button(ip_row, text="🔄 Обновить", command=refresh_ips_async).pack(side=tk.LEFT, padx=4)
    btn_toggle.config(command=lambda: stop_server() if state["running"] else start_server())
    ttk.Button(dir_row, text="📁 Выбрать...", command=choose_save_dir).pack(side=tk.LEFT, padx=3)
    ttk.Button(dir_row, text="📂 Открыть", command=lambda: open_dir(save_dir_var.get(), messagebox)).pack(side=tk.LEFT)
    ttk.Button(file_row, text="Обзор...", command=browse_file).pack(side=tk.LEFT)
    btn_send.config(command=start_send)
    combo_peers.bind("<<ComboboxSelected>>", on_peer_selected)

    notebook.bind("<<NotebookTabChanged>>", lambda _e: start_server() if notebook.index(notebook.select()) == 0 and not state["running"] else None)
    root.protocol("WM_DELETE_WINDOW", lambda: (stop_server(), root.destroy()))

    def _bring_front():
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        root.focus_force()
        root.after(250, lambda: root.attributes("-topmost", False))
        if system == "Darwin":
            try:
                subprocess.Popen(
                    [
                        "osascript",
                        "-e",
                        f'tell application "System Events" to set frontmost of first process whose unix id is {os.getpid()} to true',
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass

    root.update_idletasks()
    _bring_front()
    root.after(50, refresh_ips_async)
    root.after(150, start_server)
    threading.Thread(target=discovery_worker, daemon=True).start()

    root.mainloop()


def main():
    try:
        tk, ttk, filedialog, messagebox, root = ensure_tk()
        run_app(tk, ttk, filedialog, messagebox, root)
    except Exception:
        _fatal_error(f"Непредвиденная ошибка запуска:\n{traceback.format_exc()}")


if __name__ == "__main__":
    main()
