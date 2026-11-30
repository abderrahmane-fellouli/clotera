"""Clotera : application de cloture mensuelle (Tkinter + CustomTkinter)."""
import csv
import queue
import threading
import time
import tkinter as tk
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from tkinter import filedialog

import customtkinter as ctk
import pytweening

import db
import ui

IDLE_SECONDS = 300  # deconnexion automatique apres 5 minutes
MONTHS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août",
          "Septembre", "Octobre", "Novembre", "Décembre"]
PAGES = {  # nom : (icone, sous-titre, roles autorises, methode)
    "Tableau de bord": ("home", "Vue d'ensemble de la dernière clôture",
                        ("admin", "operateur", "auditeur"), "page_dashboard"),
    "Comptes": ("people", "Rechercher un compte et consulter son historique",
                ("admin", "operateur", "auditeur"), "page_accounts"),
    "Clôture": ("play", "Lancer ou reprendre la clôture d'un mois",
                ("admin", "operateur"), "page_closing"),
    "Rapports": ("report", "Totaux, anomalies et réconciliation",
                 ("admin", "operateur", "auditeur"), "page_report"),
    "Taux": ("settings", "Modifications contrôlées et tracées",
             ("admin",), "page_rates"),
    "Audit": ("audit", "Qui a fait quoi, et quand",
              ("admin", "auditeur"), "page_audit"),
}
REFUSALS = {  # fragment du message MySQL : (titre, conseil)
    "deja cloturee": ("Mois déjà clôturé",
                      "Aucun montant n'a été compté deux fois. Consultez le rapport."),
    "autre cloture est en cours": ("Clôture déjà en cours",
                                   "Attendez la fin du traitement avant de relancer."),
    "mois non termine": ("Mois non terminé",
                         "La clôture sera possible quand le mois sera fini."),
    "plus recent": ("Ordre des mois", "Un mois plus récent est déjà clôturé."),
    "inachevee": ("Clôture inachevée", "Reprenez et terminez d'abord cette clôture."),
}


def money(value):
    return "-" if value is None else f"{value:,.2f}".replace(",", " ")


def explain(error):
    """(type, titre, message, conseil) a partir d'une erreur."""
    code = getattr(error, "errno", None)
    text = db.message(error)
    if code in (1142, 1143, 1370):
        return ("denied", "Action non autorisée",
                "MySQL a bloqué cette action pour votre rôle.",
                "Connectez-vous avec un compte autorisé.")
    if code == 1644:
        for fragment, (title, hint) in REFUSALS.items():
            if fragment in text:
                return "warning", title, text, hint
        return "warning", "Action refusée", text, ""
    if code in (2003, 2013, 2055):
        return ("error", "Connexion perdue", text,
                "Vérifiez le service MySQL80, puis réessayez.")
    return "error", "Une erreur est survenue", text, ""


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=ui.BG)
        ctk.set_appearance_mode("dark")
        self.title("Clotera")
        self.geometry("1240x760")
        self.minsize(1040, 660)
        self.session = None
        self.running = False
        self.page = "Tableau de bord"
        self.last_activity = time.time()
        self.toasts = ui.Toaster(self)
        for event in ("<KeyPress>", "<ButtonPress>", "<Motion>"):
            self.bind_all(event, self.touch, add="+")
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.show_login()
        self.after(1000, self.check_idle)

    # ---------- messages ----------
    def alert(self, error):
        kind, title, text, hint = explain(error)
        ui.Dialog(self, kind, title, text, hint)

    # ---------- session ----------
    def touch(self, _event=None):
        self.last_activity = time.time()

    def check_idle(self):
        if self.running:
            self.touch()
        elif self.session and time.time() - self.last_activity > IDLE_SECONDS:
            self.logout()
            self.toasts.show("info", "Session expirée",
                             "Déconnexion automatique après 5 minutes d'inactivité.")
        self.after(1000, self.check_idle)

    def blocked(self):
        if self.running:
            self.toasts.show("warning", "Clôture en cours",
                             "Patientez jusqu'a la fin du traitement.")
        return self.running

    def quit_app(self):
        if self.blocked():
            return
        if self.session:
            self.session.close()
        self.destroy()

    def logout(self):
        if self.blocked():
            return
        if self.session:
            self.session.close()
            self.session = None
        self.page = "Tableau de bord"
        self.show_login()

    def clear(self):
        for child in self.winfo_children():
            child.destroy()

    # ---------- connexion ----------
    def show_login(self):
        self.clear()
        root = ctk.CTkFrame(self, fg_color=ui.BG, corner_radius=0)
        root.pack(fill="both", expand=True)

        art = tk.Canvas(root, bg=ui.SIDEBAR, highlightthickness=0)
        art.place(relx=0, rely=0, relwidth=0.45, relheight=1)

        def paint(_event=None):
            art.delete("all")
            s = ui.scale_of(art)
            w, h = art.winfo_width(), art.winfo_height()
            for x, y, r, color in ((0.95, 0.08, 190, "#1B2358"), (0.95, 0.08, 120, "#27307A"),
                                   (0.05, 0.98, 230, "#161E4A"), (0.05, 0.98, 130, "#23206B")):
                art.create_oval(x * w - r * s, y * h - r * s, x * w + r * s,
                                y * h + r * s, fill=color, outline="")
            x = 55 * s
            art.create_text(x, h * 0.34, text="CLOTERA", anchor="w", fill="#FFFFFF",
                            font=(ui.FONT_BOLD, -int(46 * s)))
            art.create_text(x, h * 0.34 + 58 * s, text="La clôture mensuelle, maîtrisée.",
                            anchor="w", fill="#A5B4FC", font=(ui.FONT, -int(18 * s)))
            for number, text in enumerate(("Reprise après interruption",
                                           "Protection contre le double comptage",
                                           "Rôles contrôlés par MySQL")):
                y = h * 0.34 + (125 + number * 40) * s
                art.create_oval(x, y - 5 * s, x + 10 * s, y + 5 * s,
                                fill="#34D399", outline="")
                art.create_text(x + 24 * s, y, text=text, anchor="w", fill="#E0E7FF",
                                font=(ui.FONT, -int(14 * s)))

        art.bind("<Configure>", paint)

        side = ctk.CTkFrame(root, fg_color=ui.BG, corner_radius=0)
        side.place(relx=0.45, rely=0, relwidth=0.55, relheight=1)
        box = ui.card(side, width=420, height=430, corner_radius=24)
        ui.label(box, "Bon retour", 28, bold=True).place(x=40, y=38)
        ui.label(box, "Connectez-vous a votre espace", 13, ui.MUTED).place(x=40, y=80)

        def field(y, title, placeholder, **kw):
            ui.label(box, title, 12, ui.MUTED, bold=True).place(x=40, y=y)
            entry = ctk.CTkEntry(box, width=340, height=46, corner_radius=12,
                                 border_width=1, border_color=ui.BORDER,
                                 fg_color=ui.SURFACE_2, text_color=ui.TEXT,
                                 font=ui.font(14), placeholder_text=placeholder, **kw)
            entry.place(x=40, y=y + 28)
            return entry

        user = field(128, "UTILISATEUR", "clo_operateur")
        password = field(220, "MOT DE PASSE", "Votre mot de passe", show="•")

        def shake(p):
            offset = 22 * (1 - p) * (1 if int(p * 12) % 2 == 0 else -1)
            box.place(relx=0.5, rely=0.5, x=offset if p < 1 else 0, anchor="center")

        def fail(title, text):
            for entry in (user, password):
                entry.configure(border_color=ui.DANGER)
            self.toasts.show("error", title, text)
            ui.tween(box, 450, shake, ease=pytweening.linear)

        def sign_in(_event=None):
            name, secret = user.get().strip(), password.get()
            if not name or not secret:
                fail("Champs manquants", "Saisissez l'utilisateur et le mot de passe.")
                return
            try:
                self.session = db.Session(name, secret)
            except Exception as exc:
                password.delete(0, "end")
                fail("Connexion refusée", str(exc) if isinstance(exc, PermissionError)
                     else db.message(exc))
                return
            self.touch()
            self.build_shell()
            self.toasts.show("success", "Connexion reussie",
                             f"Bienvenue. Rôle : {self.session.role}.", 3000)

        ui.button(box, "Se connecter", sign_in, width=340, height=48).place(x=40, y=338)
        ui.label(box, "Les droits sont vérifiés par la base de données.", 11,
                 ui.MUTED).place(relx=0.5, y=405, anchor="center")
        user.bind("<Return>", sign_in)
        password.bind("<Return>", sign_in)
        ui.tween(box, 600, lambda p: box.place(relx=0.5, rely=0.62 - 0.12 * p,
                                               anchor="center"),
                 ease=pytweening.easeOutBack)

    # ---------- structure ----------
    def build_shell(self):
        self.clear()
        side = ctk.CTkFrame(self, width=236, corner_radius=0, fg_color=ui.SIDEBAR)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(24, 26))
        mark = ctk.CTkFrame(brand, width=40, height=40, corner_radius=12,
                            fg_color="#6366F1")
        mark.pack(side="left")
        ui.label(mark, "C", 20, "#FFFFFF", True).place(relx=0.5, rely=0.5,
                                                      anchor="center")
        ui.label(brand, "Clotera", 21, "#FFFFFF", True).pack(side="left", padx=12)

        allowed = [n for n, p in PAGES.items() if self.session.role in p[2]]
        nav = ctk.CTkFrame(side, fg_color="transparent", height=len(allowed) * 52)
        nav.pack(fill="x")
        self.indicator = ctk.CTkFrame(nav, width=4, height=28, corner_radius=2,
                                      fg_color="#818CF8")
        self.indicator_y = 8
        self.buttons, self.positions = {}, {}
        for number, name in enumerate(allowed):
            y = number * 52
            row = ctk.CTkButton(nav, text="      " + name, anchor="w", width=204,
                                height=44, corner_radius=12, fg_color="transparent",
                                hover=False, text_color="#AEB8DA",
                                font=ui.font(14, True),
                                command=lambda n=name: self.open_page(n))
            row.place(x=18, y=y)
            symbol = ui.icon(row, PAGES[name][0], 15, "#AEB8DA", fg_color="transparent",
                             width=22, height=22)
            symbol.place(x=12, y=11)
            symbol.bind("<Button-1>", lambda _e, n=name: self.open_page(n))
            self.buttons[name], self.positions[name] = (row, symbol), y + 8
            for widget in (row, symbol):
                widget.bind("<Enter>", lambda _e, n=name: self.paint_nav(n, True), add="+")
                widget.bind("<Leave>", lambda _e, n=name: self.paint_nav(n), add="+")

        for text, command in (("Déconnexion", self.logout),
                              ("Thème clair / sombre", self.toggle_theme)):
            ctk.CTkButton(side, text=text, height=40, corner_radius=12,
                          fg_color="#1A2249", hover_color="#27316A",
                          text_color="#D6DCF5", font=ui.font(12, True),
                          command=command).pack(side="bottom", fill="x", padx=18,
                                                pady=(0, 10))
        who = ctk.CTkFrame(side, fg_color="#171F43", corner_radius=14, height=64)
        who.pack(side="bottom", fill="x", padx=18, pady=(0, 16))
        who.pack_propagate(False)
        avatar = ctk.CTkFrame(who, width=38, height=38, corner_radius=19,
                              fg_color="#34D399")
        avatar.pack(side="left", padx=(12, 10))
        ui.label(avatar, self.session.role[0].upper(), 15, "#06281C", True).place(
            relx=0.5, rely=0.5, anchor="center")
        info = ctk.CTkFrame(who, fg_color="transparent")
        info.pack(side="left")
        ui.label(info, self.session.user, 12, "#FFFFFF", True, height=18).pack(anchor="w")
        ui.label(info, self.session.role.capitalize(), 11, "#8E9AC4",
                 height=16).pack(anchor="w")

        self.host = ctk.CTkFrame(self, fg_color=ui.BG, corner_radius=0)
        self.host.pack(side="left", fill="both", expand=True)
        self.open_page(self.page)

    def toggle_theme(self):
        if self.blocked():
            return
        ctk.set_appearance_mode(
            "light" if ctk.get_appearance_mode() == "Dark" else "dark")
        self.build_shell()

    def paint_nav(self, name, hover=False):
        row, symbol = self.buttons[name]
        active = name == self.page
        back = "#222C63" if active else "#1A2249" if hover else ui.SIDEBAR
        row.configure(fg_color=back, text_color="#FFFFFF" if active else "#AEB8DA")
        symbol.configure(fg_color=back, text_color="#A5B4FC" if active else "#AEB8DA")

    def open_page(self, name):
        if self.blocked():
            return
        self.page = name
        for key in self.buttons:
            self.paint_nav(key)
        start, end = self.indicator_y, self.positions[name]
        self.indicator_y = end
        ui.tween(self.indicator, 300, lambda p: self.indicator.place(
            x=6, y=start + (end - start) * p))

        for child in self.host.winfo_children():
            child.destroy()
        screen = ctk.CTkFrame(self.host, fg_color=ui.BG, corner_radius=0)
        header = ctk.CTkFrame(screen, fg_color="transparent")
        header.pack(fill="x", padx=28, pady=(22, 12))
        ui.label(header, name, 26, bold=True, height=34).pack(anchor="w")
        ui.label(header, PAGES[name][1], 13, ui.MUTED, height=20).pack(anchor="w")
        self.content = ctk.CTkFrame(screen, fg_color="transparent")
        self.content.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        try:
            getattr(self, PAGES[name][3])()
        except Exception as exc:
            self.alert(exc)
        ui.tween(screen, 320, lambda p: screen.place(
            x=0, y=round(28 * (1 - p)), relwidth=1, relheight=1))

    # ---------- donnees ----------
    def closings(self):
        return self.session.query(
            "SELECT * FROM cloture_mensuelle ORDER BY periode DESC")

    def report_rows(self, period):
        return self.session.query(
            "SELECT * FROM v_rapport_cloture WHERE periode = %s ORDER BY type_compte",
            (period,))

    def empty_state(self, title, text):
        box = ui.card(self.content)
        box.pack(fill="both", expand=True)
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.place(relx=0.5, rely=0.45, anchor="center")
        ui.icon(inner, "calendar", 44, ui.MUTED).pack(pady=10)
        ui.label(inner, title, 18, bold=True).pack()
        ui.label(inner, text, 13, ui.MUTED).pack()

    # ---------- pages ----------
    def page_dashboard(self):
        closings = self.closings()
        if not closings:
            self.empty_state("Aucune clôture", "Les résultats apparaîtront ici.")
            return
        last = closings[0]
        report = self.report_rows(last["periode"])
        gap = sum((r["ecart_reconciliation"] for r in report), Decimal(0))

        banner = ctk.CTkFrame(self.content, fg_color=ui.PRIMARY, corner_radius=16,
                              height=76)
        banner.pack(fill="x")
        banner.pack_propagate(False)
        ui.label(banner, f"{MONTHS[last['periode'].month - 1]} {last['periode'].year}",
                 22, "#FFFFFF", True).pack(side="left", padx=22)
        ui.label(banner, "Dernière clôture", 12, "#E0E7FF").pack(side="left")
        ui.label(banner, f"  {last['statut']}  ", 12, "#111827", True,
                 fg_color="#FFFFFF", corner_radius=10, height=30
                 ).pack(side="right", padx=22)

        row = ctk.CTkFrame(self.content, fg_color="transparent")
        row.pack(fill="x", pady=14)
        for number, (title, value, symbol, color, formatter) in enumerate((
                ("Comptes éligibles", int(last["nb_comptes"]), "people", ui.INFO, str),
                ("Traités avec succès", int(last["nb_traites"]), "check", ui.SUCCESS, str),
                ("En erreur", int(last["nb_erreurs"]), "warning", ui.WARNING, str),
                ("Écart de réconciliation", gap, "scale",
                 ui.SUCCESS if gap == 0 else ui.DANGER, money))):
            row.grid_columnconfigure(number, weight=1, uniform="cards")
            ui.StatCard(row, title, value, symbol, color, formatter).grid(
                row=0, column=number, sticky="ew",
                padx=(0 if number == 0 else 7, 0 if number == 3 else 7))
        box = ui.card(self.content)
        box.pack(fill="both", expand=True)
        ui.label(box, "Montants par type de compte (DH)", 15, bold=True).pack(
            anchor="w", padx=20, pady=(14, 0))
        data = [(r["type_compte"], r["total_interets"], r["total_agios"],
                 r["total_frais"]) for r in report]
        ui.BarChart(box, data).pack(fill="both", expand=True, padx=16, pady=(4, 14))

    def page_accounts(self):
        top = ctk.CTkFrame(self.content, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        search = ctk.CTkEntry(top, width=320, height=40, corner_radius=10,
                              border_width=1, border_color=ui.BORDER,
                              fg_color=ui.SURFACE, font=ui.font(13),
                              placeholder_text="Numéro de compte ou nom du client")
        search.pack(side="left")
        kind = ctk.CTkOptionMenu(
            top, height=40, corner_radius=10, fg_color=ui.SURFACE_2,
            button_color=ui.PRIMARY, text_color=ui.TEXT, font=ui.font(13),
            values=["Tous"] + [r["code"] for r in
                               self.session.query("SELECT code FROM type_compte")])
        kind.pack(side="left", padx=10)
        accounts = ui.DataTable(self.content, ("Compte", "Client", "Type", "Solde (DH)",
                                               "Statut"), 6, (80, 220, 110, 160, 90),
                                "Aucun compte trouve")
        accounts.pack(fill="both", expand=True)
        title = ui.label(self.content, "Sélectionnez un compte pour voir ses opérations",
                         14, bold=True)
        title.pack(anchor="w", pady=(10, 6))
        operations = ui.DataTable(self.content, ("Date", "Operation", "Motif",
                                                 "Montant (DH)"), 5, (180, 120, 120, 140),
                                  "Aucune opération à afficher")
        operations.pack(fill="both", expand=True)

        def load(_event=None):
            text = search.get().strip()
            sql = ("SELECT c.id_compte, CONCAT(k.nom,' ',k.prenom) AS client, "
                   "c.type_compte, c.solde, c.statut FROM compte c "
                   "JOIN client k ON k.id_client = c.id_client WHERE 1=1")
            params = []
            if text.isdigit():
                sql += " AND c.id_compte = %s"
                params.append(int(text))
            elif text:
                sql += " AND CONCAT(k.nom,' ',k.prenom) LIKE %s"
                params.append(f"%{text}%")
            if kind.get() != "Tous":
                sql += " AND c.type_compte = %s"
                params.append(kind.get())
            try:
                rows = self.session.query(sql + " ORDER BY c.id_compte LIMIT 200", params)
            except Exception as exc:
                self.alert(exc)
                return
            accounts.set_rows(
                [(r["id_compte"], r["client"], r["type_compte"], money(r["solde"]),
                  r["statut"]) for r in rows],
                ["bad" if r["solde"] < 0 else None for r in rows])
            operations.set_rows([])

        def select(_event=None):
            chosen = accounts.tree.selection()
            if not chosen:
                return
            account = int(accounts.tree.item(chosen[0])["values"][0])
            try:
                rows = self.session.query(
                    "SELECT date_operation, type_operation, motif, montant FROM operation "
                    "WHERE id_compte = %s ORDER BY date_operation DESC LIMIT 200",
                    (account,))
            except Exception as exc:
                self.alert(exc)
                return
            title.configure(text=f"Opérations du compte {account}")
            operations.set_rows(
                [(r["date_operation"], r["type_operation"], r["motif"],
                  money(r["montant"])) for r in rows],
                ["good" if r["type_operation"] == "DEPOT" else "warn" for r in rows])

        ui.button(top, "Rechercher", load, width=130).pack(side="left")
        search.bind("<Return>", load)
        kind.configure(command=load)
        accounts.tree.bind("<<TreeviewSelect>>", select)
        load()

    def page_closing(self):
        panel = ui.card(self.content, height=250)
        panel.pack(fill="x")
        panel.pack_propagate(False)
        left = ctk.CTkFrame(panel, fg_color="transparent")
        left.pack(side="left", fill="y", padx=26, pady=22)
        ui.label(left, "Période à clôturer", 16, bold=True).pack(anchor="w")
        choose = ctk.CTkFrame(left, fg_color="transparent")
        choose.pack(anchor="w", pady=14)
        previous = date.today().replace(day=1).toordinal() - 1
        previous = date.fromordinal(previous)
        menus = []
        for values, current, width in (
                (MONTHS, MONTHS[previous.month - 1], 160),
                ([str(y) for y in range(previous.year - 3, previous.year + 2)],
                 str(previous.year), 100)):
            menu = ctk.CTkOptionMenu(choose, values=values, width=width, height=42,
                                     corner_radius=10, fg_color=ui.SURFACE_2,
                                     button_color=ui.PRIMARY, text_color=ui.TEXT,
                                     font=ui.font(14))
            menu.set(current)
            menu.pack(side="left", padx=(0, 10))
            menus.append(menu)
        launch_button = ui.button(left, "Lancer / reprendre la clôture", width=270,
                                  height=46)
        launch_button.pack(anchor="w", pady=(8, 0))

        right = ctk.CTkFrame(panel, fg_color="transparent")
        right.pack(side="right", fill="both", expand=True, padx=26, pady=18)
        symbol = ui.MorphIcon(right)
        symbol.pack()
        status = ui.label(right, "Pret", 14, bold=True)
        status.pack(pady=(6, 4))
        bar = ctk.CTkProgressBar(right, height=10, corner_radius=5,
                                 progress_color=ui.PRIMARY, fg_color=ui.SURFACE_2)
        bar.set(0)
        bar.pack(fill="x", padx=30)

        ui.label(self.content, "Historique", 15, bold=True).pack(anchor="w", pady=(14, 6))
        history = ui.DataTable(self.content, ("Periode", "Statut", "Eligibles", "Traites",
                                              "Erreurs", "Lancé par"), 6,
                               (90, 110, 80, 80, 80, 200), "Aucune clôture")
        history.pack(fill="both", expand=True)

        def refresh():
            rows = self.closings()
            history.set_rows(
                [(f"{c['periode']:%Y-%m}", c["statut"], c["nb_comptes"],
                  c["nb_traites"], c["nb_erreurs"], c["lance_par"]) for c in rows],
                ["good" if c["statut"] == "TERMINEE" else "warn" for c in rows])

        refresh()
        results = queue.Queue()

        def watch(period):
            try:
                outcome = results.get_nowait()
            except queue.Empty:
                outcome = "attente"
            if outcome == "attente":
                try:
                    found = self.session.query(
                        "SELECT * FROM cloture_mensuelle WHERE periode = %s", (period,))
                    if found and found[0]["nb_comptes"]:
                        done = found[0]["nb_traites"] + found[0]["nb_erreurs"]
                        bar.set(done / found[0]["nb_comptes"])
                        status.configure(
                            text=f"{done} / {found[0]['nb_comptes']} comptes")
                except Exception:
                    pass  # le resultat final affichera l'erreur
                self.after(400, watch, period)
                return
            self.running = False
            launch_button.configure(state="normal")
            symbol.finish(outcome is None)
            try:
                refresh()
            except Exception as exc:
                self.alert(exc)
                return
            if outcome is None:
                bar.set(1)
                bar.configure(progress_color=ui.SUCCESS)
                status.configure(text="Clôture terminée", text_color=ui.SUCCESS)
                self.toasts.show("success", "Clôture terminée",
                                 "Consultez le rapport et les comptes en erreur.")
            else:
                bar.set(0)
                status.configure(text=explain(outcome)[1], text_color=ui.DANGER)
                self.after(700, self.alert, outcome)

        def start(period):
            self.running = True
            launch_button.configure(state="disabled")
            bar.set(0)
            bar.configure(progress_color=ui.PRIMARY)
            status.configure(text="Traitement en cours...", text_color=ui.TEXT)
            symbol.spin()

            def work():  # aucun appel Tkinter dans ce thread
                try:
                    self.session.run_closing(period)
                    results.put(None)
                except Exception as exc:
                    results.put(exc)

            threading.Thread(target=work, daemon=True).start()
            self.after(700, watch, period)

        def ask():
            if self.running:
                return
            period = date(int(menus[1].get()), MONTHS.index(menus[0].get()) + 1, 1)
            ui.Dialog(self, "info", "Confirmer la clôture",
                      f"Clôturer {menus[0].get()} {menus[1].get()} ?",
                      "Les intérêts, agios et frais seront enregistrés sur les comptes.",
                      confirm=lambda: start(period), confirm_text="Cloturer")

        launch_button.configure(command=ask)

    def page_report(self):
        periods = [f"{c['periode']:%Y-%m}" for c in self.closings()]
        if not periods:
            self.empty_state("Aucun rapport", "Aucune clôture n'a encore été lancée.")
            return
        top = ctk.CTkFrame(self.content, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        menu = ctk.CTkOptionMenu(top, values=periods, height=40, corner_radius=10,
                                 fg_color=ui.SURFACE_2, button_color=ui.PRIMARY,
                                 text_color=ui.TEXT, font=ui.font(13))
        menu.pack(side="left")
        columns = ("Type", "Comptes", "Interets", "Agios", "Frais", "Variation", "Ecart")
        summary = ui.DataTable(self.content, columns, 4, (110,) + (95,) * 6)
        summary.pack(fill="x")
        ui.label(self.content, "Comptes en erreur", 15, bold=True).pack(
            anchor="w", pady=(14, 6))
        errors = ui.DataTable(self.content, ("Compte", "Code", "Message"), 6,
                              (90, 80, 500), "Aucun compte en erreur")
        errors.pack(fill="both", expand=True)
        data = {"summary": [], "errors": []}

        def load(_choice=None):
            period = datetime.strptime(menu.get(), "%Y-%m").date()
            try:
                report = self.report_rows(period)
                failed = self.session.query(
                    "SELECT id_compte, code_mysql, message FROM v_comptes_erreur "
                    "WHERE periode = %s ORDER BY id_compte", (period,))
            except Exception as exc:
                self.alert(exc)
                return
            keys = ("total_interets", "total_agios", "total_frais",
                    "variation_soldes", "ecart_reconciliation")
            data["summary"] = [[r["type_compte"], r["nb_comptes"]] +
                               [r[k] for k in keys] for r in report]
            if report:
                data["summary"].append(
                    ["TOTAL", sum(r["nb_comptes"] for r in report)] +
                    [sum(r[k] for r in report) for k in keys])
            data["errors"] = [[r["id_compte"], r["code_mysql"], r["message"]]
                              for r in failed]
            summary.set_rows([row[:2] + [money(v) for v in row[2:]]
                              for row in data["summary"]])
            errors.set_rows(data["errors"], ["bad"] * len(failed))

        def export():
            path = filedialog.asksaveasfilename(
                defaultextension=".csv", initialfile=f"rapport_{menu.get()}.csv",
                filetypes=[("CSV", "*.csv")])
            if not path:
                return
            try:
                with open(path, "w", newline="", encoding="utf-8-sig") as file:
                    writer = csv.writer(file, delimiter=";")
                    writer.writerow(["Periode", menu.get()])
                    writer.writerow(columns)
                    writer.writerows(data["summary"])
                    writer.writerow([])
                    writer.writerow(["Compte", "Code", "Message"])
                    writer.writerows(data["errors"])
                self.toasts.show("success", "Rapport exporte", "Fichier CSV enregistré.")
            except OSError as exc:
                self.toasts.show("error", "Export impossible", str(exc))

        menu.configure(command=load)
        ui.button(top, "Exporter en CSV", export, width=160).pack(side="right")
        load()

    def page_rates(self):
        types = {r["code"]: r for r in self.session.query("SELECT * FROM type_compte")}
        form = ui.card(self.content)
        form.pack(fill="x")
        menu = ctk.CTkSegmentedButton(form, values=list(types), height=40,
                                      selected_color=ui.PRIMARY,
                                      selected_hover_color=ui.PRIMARY_HOVER,
                                      font=ui.font(13, True))
        menu.grid(row=0, column=0, columnspan=2, sticky="w", padx=24, pady=(22, 10))
        fields = (("taux_crediteur", "Taux créditeur (0.025 = 2,5 %)"),
                  ("taux_debiteur", "Taux débiteur"),
                  ("frais_fixes", "Frais fixes (DH)"),
                  ("seuil_exoneration", "Seuil d'exonération (vide = aucun)"))
        entries = {}
        for number, (key, text) in enumerate(fields):
            form.grid_columnconfigure(number % 2, weight=1)
            cell = ctk.CTkFrame(form, fg_color="transparent")
            cell.grid(row=1 + number // 2, column=number % 2, sticky="ew",
                      padx=24, pady=8)
            ui.label(cell, text, 12, ui.MUTED, True).pack(anchor="w")
            entries[key] = ctk.CTkEntry(cell, height=42, corner_radius=10,
                                        border_width=1, border_color=ui.BORDER,
                                        fg_color=ui.SURFACE_2, font=ui.font(14))
            entries[key].pack(fill="x")

        def load(_choice=None):
            for key, entry in entries.items():
                entry.delete(0, "end")
                entry.configure(border_color=ui.BORDER)
                value = types[menu.get()][key]
                if value is not None:
                    entry.insert(0, str(value))

        def apply(code, values):
            try:
                self.session.change_rates(code, *values)
            except Exception as exc:
                self.alert(exc)
                return
            self.open_page("Taux")
            self.toasts.show("success", "Taux enregistrés",
                             "La modification est tracée dans l'audit.")

        def save():
            values, invalid = [], False
            for key, _text in fields:
                entries[key].configure(border_color=ui.BORDER)
                text = entries[key].get().strip().replace(",", ".")
                if not text and key == "seuil_exoneration":
                    values.append(None)
                    continue
                try:
                    number = Decimal(text)
                    if (not number.is_finite() or number < 0
                            or (key.startswith("taux") and number > 1)):
                        raise InvalidOperation
                    values.append(number)
                except InvalidOperation:
                    entries[key].configure(border_color=ui.DANGER)
                    invalid = True
            if invalid:
                self.toasts.show("error", "Valeurs invalides",
                                 "Corrigez les champs en rouge : nombres positifs, "
                                 "taux entre 0 et 1.")
                return
            code = menu.get()
            ui.Dialog(self, "warning", "Modifier les taux ?",
                      f"Les nouvelles valeurs s'appliqueront au type {code}.",
                      "L'ancienne et la nouvelle valeur seront enregistrees.",
                      confirm=lambda: apply(code, values), confirm_text="Enregistrer")

        menu.set(next(iter(types)))
        menu.configure(command=load)
        ui.button(form, "Enregistrer les modifications", save, width=260).grid(
            row=3, column=0, sticky="w", padx=24, pady=(14, 22))
        load()

    def page_audit(self):
        rows = self.session.query(
            "SELECT date_action, utilisateur, action, details FROM journal_audit "
            "ORDER BY id_audit DESC LIMIT 500")
        table = ui.DataTable(self.content, ("Date", "Utilisateur", "Action", "Details"),
                             14, (160, 170, 150, 520), "Aucune action enregistrée")
        table.pack(fill="both", expand=True)
        table.set_rows([(r["date_action"], r["utilisateur"], r["action"], r["details"])
                        for r in rows])
        detail = ui.label(self.content, "Sélectionnez une ligne pour lire le détail.", 12,
                          ui.MUTED, wraplength=900, justify="left")
        detail.pack(anchor="w", pady=(10, 0))

        def show(_event=None):
            chosen = table.tree.selection()
            if chosen:
                detail.configure(text=table.tree.item(chosen[0])["values"][3])

        table.tree.bind("<<TreeviewSelect>>", show)


if __name__ == "__main__":
    App().mainloop()
