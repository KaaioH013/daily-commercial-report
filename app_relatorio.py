"""Aplicativo desktop para o relatorio comercial — interface CustomTkinter."""

from __future__ import annotations

import contextlib
import importlib
import io
import queue
import re
import sys
import threading
import traceback
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import BooleanVar, StringVar, messagebox

import customtkinter as ctk

import log_store
from app_paths import project_root
from env_settings import (
    DbSettings,
    EmailSettings,
    env_path,
    load_db_settings,
    load_dotenv_into_environ,
    load_email_settings,
    preview_email,
    restore_production_defaults,
    save_db_settings,
    save_email_settings,
    test_db_connection,
)

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

APP_TITLE = "Daily Commercial Report"
YYYY_MM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

FONT_TITLE = ("Segoe UI", 15, "bold")
FONT_NORMAL = ("Segoe UI", 13)
FONT_SMALL = ("Segoe UI", 11)
FONT_LOG = ("Consolas", 11)


class RelatorioApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("940x700")
        self.minsize(820, 600)

        self._events: queue.Queue[tuple[str, object]] = queue.Queue()
        self._running = False

        # E-mail (.env)
        self.email_automatico_para = StringVar()
        self.email_automatico_cc = StringVar()
        self.email_manual_para = StringVar()
        self.email_manual_cc = StringVar()

        # SQL
        self.db_server = StringVar()
        self.db_database = StringVar(value="INDUSTRIAL")
        self.db_user = StringVar()
        self.db_password = StringVar()
        self.db_driver = StringVar()
        self._db_test_running = False

        # Período livre
        self.periodo_ini = StringVar()
        self.periodo_fim = StringVar()
        self.periodo_send_email = BooleanVar(value=False)

        # Relatório e fechamento
        self.daily_send_email = BooleanVar(value=False)
        self.closing_send_email = BooleanVar(value=False)
        self.closing_month = StringVar(value=self._previous_month())

        self.output_path = project_root() / "relatorio_email.html"

        self._build_ui()
        self._load_email_form()
        self._refresh_email_preview()
        self.after(150, self._process_events)

    # ------------------------------------------------------------------
    # Construção da UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Cabeçalho
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        top.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(top, text=APP_TITLE, font=FONT_TITLE).grid(row=0, column=0, sticky="w")
        self.mode_badge = ctk.CTkLabel(top, text="", font=FONT_SMALL)
        self.mode_badge.grid(row=0, column=2, sticky="e")

        # Abas
        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)
        for name in (
            "Relatorio diario",
            "Fechamento de mes",
            "E-mails (.env)",
            "Configuracao SQL",
            "Periodo Personalizado",
        ):
            self.tabview.add(name)

        self._build_daily_tab()
        self._build_closing_tab()
        self._build_email_tab()
        self._build_sql_tab()
        self._build_periodo_tab()
        self._build_footer()

    def _t(self, name: str) -> ctk.CTkFrame:
        return self.tabview.tab(name)

    def _build_daily_tab(self) -> None:
        tab = self._t("Relatorio diario")

        ctk.CTkLabel(
            tab,
            text="Gera o relatorio do mes atual considerando o dia anterior.",
            wraplength=780,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=(0, 12))

        ctk.CTkCheckBox(
            tab,
            text="Enviar e-mail ao concluir",
            variable=self.daily_send_email,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=4)

        ctk.CTkLabel(
            tab,
            text="Desmarcado: gera somente o HTML, sem enviar e-mail.",
            font=FONT_SMALL,
            text_color="gray",
        ).pack(anchor="w", pady=(0, 14))

        ctk.CTkButton(
            tab,
            text="Gerar relatorio diario",
            command=self.run_daily_report,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=4)

    def _build_closing_tab(self) -> None:
        tab = self._t("Fechamento de mes")

        ctk.CTkLabel(
            tab,
            text=(
                "Use quando o dia 1 caiu em feriado/fim de semana ou o relatorio nao "
                "foi rodado. Ele gera o painel completo do mes informado."
            ),
            wraplength=780,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=(0, 12))

        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(anchor="w", fill="x", pady=4)
        ctk.CTkLabel(row, text="Mes fechado (YYYY-MM):", font=FONT_NORMAL).pack(side="left")
        ctk.CTkEntry(row, textvariable=self.closing_month, width=120, font=FONT_NORMAL).pack(
            side="left", padx=(10, 0)
        )

        ctk.CTkCheckBox(
            tab,
            text="Enviar e-mail ao concluir",
            variable=self.closing_send_email,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=(12, 4))

        ctk.CTkLabel(
            tab,
            text="Desmarcado: gera somente o HTML, sem enviar e-mail.",
            font=FONT_SMALL,
            text_color="gray",
        ).pack(anchor="w", pady=(0, 14))

        ctk.CTkButton(
            tab,
            text="Gerar painel completo do mes fechado",
            command=self.run_closing_report,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=4)

    def _build_email_tab(self) -> None:
        tab = self._t("E-mails (.env)")

        ctk.CTkLabel(
            tab,
            text=(
                "Destinatarios ficam no .env. Envio automatico (agendamento/diario) usa "
                "EMAIL_AUTOMATICO_*; fechamento, periodo e rascunho usam EMAIL_MANUAL_*."
            ),
            wraplength=780,
            font=FONT_NORMAL,
        ).pack(anchor="w", pady=(0, 12))

        form = ctk.CTkFrame(tab, fg_color="transparent")
        form.pack(fill="x", pady=6)
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            form,
            text="Envio automatico (agendamento / diario)",
            font=FONT_NORMAL,
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(4, 6))

        ctk.CTkLabel(form, text="Para:", font=FONT_NORMAL, anchor="w").grid(
            row=1, column=0, sticky="w", pady=5
        )
        ctk.CTkEntry(form, textvariable=self.email_automatico_para, font=FONT_NORMAL).grid(
            row=1, column=1, sticky="ew", padx=(10, 0), pady=5
        )
        ctk.CTkLabel(form, text="Cc:", font=FONT_NORMAL, anchor="w").grid(
            row=2, column=0, sticky="w", pady=5
        )
        ctk.CTkEntry(form, textvariable=self.email_automatico_cc, font=FONT_NORMAL).grid(
            row=2, column=1, sticky="ew", padx=(10, 0), pady=5
        )

        ctk.CTkLabel(
            form,
            text="Envio manual (fechamento / periodo / rascunho)",
            font=FONT_NORMAL,
            anchor="w",
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(14, 6))

        ctk.CTkLabel(form, text="Para:", font=FONT_NORMAL, anchor="w").grid(
            row=4, column=0, sticky="w", pady=5
        )
        ctk.CTkEntry(form, textvariable=self.email_manual_para, font=FONT_NORMAL).grid(
            row=4, column=1, sticky="ew", padx=(10, 0), pady=5
        )
        ctk.CTkLabel(form, text="Cc:", font=FONT_NORMAL, anchor="w").grid(
            row=5, column=0, sticky="w", pady=5
        )
        ctk.CTkEntry(form, textvariable=self.email_manual_cc, font=FONT_NORMAL).grid(
            row=5, column=1, sticky="ew", padx=(10, 0), pady=5
        )

        btns = ctk.CTkFrame(tab, fg_color="transparent")
        btns.pack(anchor="w", pady=10)
        ctk.CTkButton(btns, text="Salvar configuracoes", command=self.save_email_form, font=FONT_NORMAL).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(
            btns, text="Restaurar padrao de producao", command=self.restore_email_defaults, font=FONT_NORMAL
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Recarregar .env", command=self.reload_email_form, font=FONT_NORMAL).pack(
            side="left"
        )

        self.email_preview = ctk.CTkLabel(
            tab, text="", wraplength=780, justify="left", font=FONT_SMALL
        )
        self.email_preview.pack(anchor="w", fill="x", pady=(8, 0))

    def _build_sql_tab(self) -> None:
        tab = self._t("Configuracao SQL")

        ctk.CTkLabel(
            tab,
            text="Configure as credenciais do banco de dados SQL Server.",
            wraplength=780,
            font=FONT_NORMAL,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        fields = [
            ("Servidor (DB_SERVER):", "db_server", ""),
            ("Banco de dados (DB_DATABASE):", "db_database", ""),
            ("Usuario (DB_USER):", "db_user", ""),
            ("Senha (DB_PASSWORD):", "db_password", "*"),
            ("Driver ODBC (opcional):", "db_driver", ""),
        ]

        for i, (lbl, attr, show) in enumerate(fields, start=1):
            ctk.CTkLabel(tab, text=lbl, font=FONT_NORMAL, anchor="e", width=230).grid(
                row=i, column=0, sticky="e", padx=(0, 10), pady=5
            )
            ctk.CTkEntry(tab, textvariable=getattr(self, attr), font=FONT_NORMAL, show=show).grid(
                row=i, column=1, sticky="ew", pady=5
            )

        tab.grid_columnconfigure(1, weight=1)

        self.db_status_lbl = ctk.CTkLabel(
            tab, text="", wraplength=640, anchor="w", font=FONT_SMALL
        )
        self.db_status_lbl.grid(
            row=len(fields) + 1, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )

        btn_row = ctk.CTkFrame(tab, fg_color="transparent")
        btn_row.grid(row=len(fields) + 2, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ctk.CTkButton(btn_row, text="Testar conexao", command=self._test_db, font=FONT_NORMAL).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(btn_row, text="Salvar", command=self._save_db, font=FONT_NORMAL).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(btn_row, text="Recarregar do .env", command=self._reload_db, font=FONT_NORMAL).pack(
            side="left"
        )

        self._reload_db()

    def _build_periodo_tab(self) -> None:
        tab = self._t("Periodo Personalizado")

        ctk.CTkLabel(
            tab,
            text=(
                "Gera o relatorio para um intervalo de datas livre.\n"
                "Util para auditorias, fechamentos retroativos ou periodos especificos."
            ),
            wraplength=780,
            font=FONT_NORMAL,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        self.periodo_ini.set(date.today().replace(day=1).strftime("%Y-%m-%d"))
        self.periodo_fim.set(date.today().strftime("%Y-%m-%d"))

        ctk.CTkLabel(tab, text="Data inicial (AAAA-MM-DD):", anchor="e", width=230, font=FONT_NORMAL).grid(
            row=1, column=0, sticky="e", padx=(0, 10), pady=6
        )
        ctk.CTkEntry(tab, textvariable=self.periodo_ini, width=180, font=FONT_NORMAL).grid(
            row=1, column=1, sticky="w", pady=6
        )

        ctk.CTkLabel(tab, text="Data final (AAAA-MM-DD):", anchor="e", width=230, font=FONT_NORMAL).grid(
            row=2, column=0, sticky="e", padx=(0, 10), pady=6
        )
        ctk.CTkEntry(tab, textvariable=self.periodo_fim, width=180, font=FONT_NORMAL).grid(
            row=2, column=1, sticky="w", pady=6
        )

        ctk.CTkCheckBox(
            tab,
            text="Enviar e-mail ao concluir",
            variable=self.periodo_send_email,
            font=FONT_NORMAL,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))

        ctk.CTkButton(
            tab,
            text="Gerar relatorio do periodo",
            command=self.run_periodo_report,
            font=FONT_NORMAL,
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(12, 0))

        tab.grid_columnconfigure(1, weight=1)

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 8))
        footer.grid_columnconfigure(0, weight=1)

        self.status_lbl = ctk.CTkLabel(footer, text="Pronto.", font=FONT_SMALL, anchor="w")
        self.status_lbl.grid(row=0, column=0, sticky="w", pady=(0, 4))

        btns = ctk.CTkFrame(footer, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkButton(btns, text="Abrir HTML gerado", command=self.open_html, font=FONT_SMALL, width=150).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(
            btns, text="Abrir pasta do programa", command=self.open_project, font=FONT_SMALL, width=170
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns, text="Ver log completo", command=self.open_full_log, font=FONT_SMALL, width=140
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns, text="Limpar log", command=self.clear_log, font=FONT_SMALL, width=100, fg_color="gray"
        ).pack(side="right")

        self.log = ctk.CTkTextbox(footer, height=150, font=FONT_LOG, state="disabled")
        self.log.grid(row=2, column=0, sticky="ew")

    # ------------------------------------------------------------------
    # SQL
    # ------------------------------------------------------------------

    def _reload_db(self) -> None:
        s = load_db_settings()
        self.db_server.set(s.server)
        self.db_database.set(s.database or "INDUSTRIAL")
        self.db_user.set(s.user)
        self.db_password.set(s.password)
        self.db_driver.set(s.odbc_driver)
        self.db_status_lbl.configure(text="")

    def _db_settings_from_form(self) -> DbSettings:
        return DbSettings(
            server=self.db_server.get().strip(),
            database=self.db_database.get().strip() or "INDUSTRIAL",
            user=self.db_user.get().strip(),
            password=self.db_password.get().strip(),
            odbc_driver=self.db_driver.get().strip(),
        )

    def _save_db(self) -> None:
        save_db_settings(self._db_settings_from_form())
        self.db_status_lbl.configure(text="Configuracoes salvas no .env.", text_color="green")

    def _test_db(self) -> None:
        if self._db_test_running:
            return
        self._db_test_running = True
        self.db_status_lbl.configure(text="Testando conexao...", text_color=("black", "white"))
        self.update_idletasks()

        def _run() -> None:
            ok, msg = test_db_connection(self._db_settings_from_form())
            self.after(0, lambda: self._on_db_test_done(ok, msg))

        threading.Thread(target=_run, daemon=True).start()

    def _on_db_test_done(self, ok: bool, msg: str) -> None:
        self._db_test_running = False
        self.db_status_lbl.configure(text=msg, text_color="green" if ok else "red")

    # ------------------------------------------------------------------
    # Período personalizado
    # ------------------------------------------------------------------

    def run_periodo_report(self) -> None:
        ini_str = self.periodo_ini.get().strip()
        fim_str = self.periodo_fim.get().strip()
        try:
            date.fromisoformat(ini_str)
            date.fromisoformat(fim_str)
        except ValueError:
            messagebox.showerror("Data invalida", "Use o formato AAAA-MM-DD.\nEx: 2026-04-01")
            return
        enviar = self.periodo_send_email.get()
        if enviar and not self._confirm_send("manual", "Confirmar envio do periodo"):
            return
        argv = ["--periodo-livre", ini_str, fim_str, "--nao-salvar-snapshot"]
        if enviar:
            argv.extend(["--modo-envio", "manual"])
        else:
            argv.append("--sem-email")
        self._run_report(argv, label=f"Periodo {ini_str} a {fim_str}")

    # ------------------------------------------------------------------
    # E-mail
    # ------------------------------------------------------------------

    def _previous_month(self) -> str:
        today = date.today()
        if today.month == 1:
            return f"{today.year - 1}-12"
        return f"{today.year}-{today.month - 1:02d}"

    def _load_email_form(self) -> None:
        s = load_email_settings()
        self.email_automatico_para.set(s.automatico_para)
        self.email_automatico_cc.set(s.automatico_cc)
        self.email_manual_para.set(s.manual_para)
        self.email_manual_cc.set(s.manual_cc)

    def reload_email_form(self) -> None:
        self._load_email_form()
        self._refresh_email_preview()
        self._log("Configuracoes recarregadas do .env.")

    def _current_email_settings(self) -> EmailSettings:
        return EmailSettings(
            automatico_para=self.email_automatico_para.get().strip(),
            automatico_cc=self.email_automatico_cc.get().strip(),
            manual_para=self.email_manual_para.get().strip(),
            manual_cc=self.email_manual_cc.get().strip(),
        )

    def save_email_form(self) -> None:
        save_email_settings(self._current_email_settings())
        self._refresh_email_preview()
        self._log(f"Configuracoes salvas em {env_path()}.")
        messagebox.showinfo("Configuracoes salvas", "O .env foi atualizado.")

    def restore_email_defaults(self) -> None:
        if not messagebox.askyesno(
            "Limpar destinatarios",
            (
                "Isso vai limpar EMAIL_AUTOMATICO_* e EMAIL_MANUAL_* no .env.\n"
                "Voce precisara preencher de novo antes de enviar.\n\n"
                "Deseja continuar?"
            ),
        ):
            return
        s = restore_production_defaults()
        self.email_automatico_para.set(s.automatico_para)
        self.email_automatico_cc.set(s.automatico_cc)
        self.email_manual_para.set(s.manual_para)
        self.email_manual_cc.set(s.manual_cc)
        self._refresh_email_preview()
        self._log("Destinatarios de e-mail limpos no .env.")

    def _refresh_email_preview(self, *_args: object) -> None:
        preview = preview_email(self._current_email_settings())
        ok_auto = preview.automatico.ok
        ok_man = preview.manual.ok
        if ok_auto and ok_man:
            color = "green"
            badge = "E-mails: automatico e manual OK"
        elif ok_auto or ok_man:
            color = "orange"
            badge = "E-mails: configure os dois modos no .env"
        else:
            color = "red"
            badge = "E-mails: nao configurados"
        self.mode_badge.configure(text=badge, text_color=color)

        auto_cc = preview.automatico.cc
        man_cc = preview.manual.cc
        auto_err = f"\n  Erro: {preview.automatico.erro}" if not ok_auto else ""
        man_err = f"\n  Erro: {preview.manual.erro}" if not ok_man else ""
        self.email_preview.configure(
            text=(
                "Resumo (.env):\n"
                f"  Automatico — Para: {preview.automatico.para}\n"
                f"             Cc: {auto_cc}{auto_err}\n"
                f"  Manual — Para: {preview.manual.para}\n"
                f"           Cc: {man_cc}{man_err}"
            )
        )

    def _confirm_send(self, modo: str, title: str) -> bool:
        from destino_email import resolver_destinos

        settings = self._current_email_settings()
        preview = preview_email(settings)
        bloco = preview.automatico if modo == "automatico" else preview.manual
        if not bloco.ok:
            messagebox.showerror("E-mail nao configurado", bloco.erro)
            return False

        load_dotenv_into_environ()
        from env_settings import apply_email_settings_to_environ

        apply_email_settings_to_environ(settings)
        dest = resolver_destinos(modo)  # type: ignore[arg-type]
        cc_text = dest.cc or "(sem copia)"
        rotulo = "AUTOMATICO (producao/agendamento)" if modo == "automatico" else "MANUAL (fechamento/revisao)"
        return messagebox.askyesno(
            title,
            (
                f"Modo de envio: {rotulo}\n\n"
                f"Para: {dest.para}\n"
                f"Cc: {cc_text}\n\n"
                "Confirmar envio?"
            ),
        )

    # ------------------------------------------------------------------
    # Execução de relatórios
    # ------------------------------------------------------------------

    def run_daily_report(self) -> None:
        send = bool(self.daily_send_email.get())
        if send and not self._confirm_send("automatico", "Confirmar envio diario"):
            return
        argv: list[str] = []
        if send:
            argv.extend(["--modo-envio", "automatico"])
        else:
            argv.append("--sem-email")
        self._run_report(argv, "Relatorio diario")

    def run_closing_report(self) -> None:
        mes = self.closing_month.get().strip()
        if not YYYY_MM_RE.match(mes):
            messagebox.showerror("Mes invalido", "Informe o mes no formato YYYY-MM.")
            return
        send = bool(self.closing_send_email.get())
        if send and not self._confirm_send("manual", "Confirmar envio do fechamento"):
            return
        argv = ["--painel-mes", mes, "--fechar-mes", mes]
        if send:
            argv.extend(["--modo-envio", "manual"])
        else:
            argv.append("--sem-email")
        self._run_report(argv, f"Fechamento {mes}")

    def _run_report(self, argv: list[str], label: str) -> None:
        if self._running:
            messagebox.showwarning("Aguarde", "Ja existe um relatorio em execucao.")
            return
        self._running = True
        self.status_lbl.configure(text=f"Rodando: {label}...")
        self._log(f"Iniciando {label}: {' '.join(argv) or '(envio normal)'}")
        threading.Thread(target=self._worker_run_report, args=(argv, label), daemon=True).start()

    def _worker_run_report(self, argv: list[str], label: str) -> None:
        try:
            load_dotenv_into_environ()
            if "relatorio_diario" in sys.modules:
                relatorio_diario = importlib.reload(sys.modules["relatorio_diario"])
            else:
                relatorio_diario = importlib.import_module("relatorio_diario")
            if "db_config" in sys.modules:
                importlib.reload(sys.modules["db_config"])

            pythoncom = None
            try:
                pythoncom = importlib.import_module("pythoncom")
                pythoncom.CoInitialize()
            except Exception:
                pythoncom = None

            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                    code = relatorio_diario.main(argv)
            finally:
                if pythoncom is not None:
                    with contextlib.suppress(Exception):
                        pythoncom.CoUninitialize()

            self._events.put((
                "done",
                {
                    "label": label,
                    "code": int(code or 0),
                    "stdout": stdout_buf.getvalue(),
                    "stderr": stderr_buf.getvalue(),
                },
            ))
        except Exception:
            self._events.put(("error", {"label": label, "trace": traceback.format_exc()}))

    def _process_events(self) -> None:
        try:
            while True:
                kind, payload = self._events.get_nowait()
                if kind == "done":
                    self._handle_done(payload)  # type: ignore[arg-type]
                elif kind == "error":
                    self._handle_error(payload)  # type: ignore[arg-type]
        except queue.Empty:
            pass
        self.after(150, self._process_events)

    def _handle_done(self, payload: dict[str, object]) -> None:
        self._running = False
        label = str(payload["label"])
        code = int(payload["code"])
        stderr = str(payload.get("stderr") or "").strip()
        stdout = str(payload.get("stdout") or "").strip()
        log_store.append_log(label, code, stdout, stderr)
        if stdout:
            self._log(stdout.splitlines()[-1][:500])
        if stderr:
            for line in stderr.splitlines()[-8:]:
                self._log(line[:500])
        if code == 0:
            self.status_lbl.configure(text=f"Concluido: {label}.")
            messagebox.showinfo("Concluido", f"{label} concluido com sucesso.")
        else:
            self.status_lbl.configure(text=f"Erro em {label}. Codigo: {code}")
            messagebox.showerror("Erro", f"{label} terminou com erro. Veja o log.")

    def _handle_error(self, payload: dict[str, object]) -> None:
        self._running = False
        label = str(payload["label"])
        trace = str(payload["trace"])
        log_store.append_log(label, -1, "", trace)
        self.status_lbl.configure(text=f"Erro inesperado em {label}.")
        for line in trace.splitlines()[-10:]:
            self._log(line[:500])
        messagebox.showerror("Erro inesperado", f"{label} falhou. Veja o log.")

    # ------------------------------------------------------------------
    # Log e utilitários
    # ------------------------------------------------------------------

    def _log(self, message: str) -> None:
        self.log.configure(state="normal")
        for line in message.splitlines() or [message]:
            if line.strip():
                self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def open_html(self) -> None:
        if not self.output_path.exists():
            messagebox.showwarning("Arquivo nao encontrado", str(self.output_path))
            return
        webbrowser.open(str(self.output_path))

    def open_project(self) -> None:
        webbrowser.open(str(project_root()))

    def open_full_log(self) -> None:
        entries = log_store.read_log(last_n=200)
        win = ctk.CTkToplevel(self)
        win.title("Log completo de execucoes")
        win.geometry("900x600")
        win.grab_set()
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(0, weight=1)

        txt = ctk.CTkTextbox(win, font=FONT_LOG, state="normal")
        txt.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 4))

        if not entries:
            txt.insert("end", "Nenhuma execucao registrada ainda.\n")
        else:
            for e in reversed(entries):
                status = "OK" if e.get("code") == 0 else f"ERRO ({e.get('code')})"
                txt.insert("end", f"[{e.get('ts','')}] {e.get('label','')} — {status}\n")
                if e.get("stderr"):
                    txt.insert("end", f"  STDERR: {e['stderr'][:300]}\n")
                if e.get("stdout"):
                    last_line = e["stdout"].splitlines()[-1]
                    txt.insert("end", f"  OUT: {last_line[:300]}\n")
                txt.insert("end", "\n")

        txt.configure(state="disabled")

        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 10))
        ctk.CTkButton(
            btn_row,
            text="Apagar log do arquivo",
            command=lambda: self._clear_log_file(win),
            fg_color="gray",
            font=FONT_SMALL,
        ).pack(side="left")
        ctk.CTkButton(btn_row, text="Fechar", command=win.destroy, font=FONT_SMALL).pack(side="right")

    def _clear_log_file(self, win: ctk.CTkToplevel) -> None:
        if messagebox.askyesno("Confirmar", "Apagar todo o historico de execucoes?", parent=win):
            log_store.clear_log()
            win.destroy()
            self._log("Log de execucoes apagado.")


def main() -> int:
    app = RelatorioApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
