import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText

from rdflib import Graph, URIRef, Literal, Namespace
from rdflib.namespace import RDF, XSD

# OWL-RL reasoner (fast + deterministic)
try:
    from owlrl import DeductiveClosure, OWLRL_Semantics
    OWLRL_AVAILABLE = True
except Exception:
    OWLRL_AVAILABLE = False

# ----------------------------
# Config
# ----------------------------
DAKG_TTL_PATH = "ontology/dakg.ttl"        # instance data
RISK_TTL_PATH = "ontology/risk.ttl"        # ontology axioms
CACHED_TTL_PATH = "ontology/reasoned.ttl"  # persisted (materialized) output

EX = Namespace("https://invisiblecloud.example/wsdl/dakg/")

DEFAULT_PREFIXES = """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX schema: <https://schema.org/>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX geo: <http://www.w3.org/2003/01/geo/wgs84_pos#>

"""

# ----------------------------
# Risk thresholds
# ----------------------------
CURRENT_LTV_HIGH = 1.20
CURRENT_LTV_LOW = 0.80
ORIGINAL_LTV_BUMP = 1.10
MORAS_HIGH = 3
DUR_HIGH_MONTHS = 84

# ----------------------------
# Premade queries (10)
# - intentionally WITHOUT PREFIX lines (auto-prefix handles it)
# ----------------------------
PREMADE_QUERIES = [
    ("All Debtors",
     """SELECT ?debtor ?name ?civilStatus ?location ?totalDebt ?numContracts WHERE {
  ?debtor a ex:Debtor .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { ?debtor ex:civilStatus ?civilStatus }
  OPTIONAL { ?debtor ex:hasLocation ?loc . ?loc schema:name ?location }
  OPTIONAL { 
    ?debtor ex:hasContract ?c . 
    ?c ex:definesDebt ?d . 
    ?d ex:outstandingAmountEur ?totalDebt 
  }
  OPTIONAL {
    SELECT ?debtor (COUNT(?contract) as ?numContracts) WHERE {
      ?debtor ex:hasContract ?contract .
    }
    GROUP BY ?debtor
  }
}
LIMIT 100
"""),
    ("High Risk Debtors",
     """SELECT ?debtor ?name ?totalDebt ?latePayments ?currentLTV ?status ?location WHERE {
  ?debtor a ex:HighRiskDebtor .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { ?debtor ex:hasLocation ?loc . ?loc schema:name ?location }
  OPTIONAL { 
    ?debtor ex:hasContract ?contract . 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:latePaymentsCount ?latePayments .
    ?contract ex:status ?status .
    ?contract ex:currentLTV ?currentLTV
  }
}
ORDER BY DESC(?totalDebt)
LIMIT 100
"""),
    ("Medium Risk Debtors",
     """SELECT ?debtor ?name ?totalDebt ?latePayments ?currentLTV ?originalLTV ?status WHERE {
  ?debtor a ex:MediumRiskDebtor .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { 
    ?debtor ex:hasContract ?contract . 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:latePaymentsCount ?latePayments .
    ?contract ex:status ?status .
    ?contract ex:currentLTV ?currentLTV .
    ?contract ex:originalLTV ?originalLTV
  }
}
ORDER BY DESC(?latePayments)
LIMIT 100
"""),
    ("Low Risk Debtors",
     """SELECT ?debtor ?name ?totalDebt ?latePayments ?currentLTV ?status ?durationMonths WHERE {
  ?debtor a ex:LowRiskDebtor .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { 
    ?debtor ex:hasContract ?contract . 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:latePaymentsCount ?latePayments .
    ?contract ex:status ?status .
    ?contract ex:currentLTV ?currentLTV .
    ?contract ex:durationMonths ?durationMonths
  }
}
ORDER BY ?totalDebt
LIMIT 100
"""),
    ("High Risk Contracts",
     """SELECT ?contract ?debtor ?debtorName ?status ?totalDebt ?latePayments ?currentLTV ?originalLTV ?financed ?downPayment WHERE {
  ?contract a ex:HighRiskContract .
  OPTIONAL { ?contract ex:status ?status }
  OPTIONAL { ?contract ex:currentLTV ?currentLTV }
  OPTIONAL { ?contract ex:originalLTV ?originalLTV }
  OPTIONAL { ?contract ex:originalLoanAmountEur ?financed }
  OPTIONAL { ?contract ex:downPaymentEur ?downPayment }
  OPTIONAL { 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:latePaymentsCount ?latePayments .
    ?debt ex:obligor ?debtor .
    ?debtor foaf:name ?debtorName
  }
}
ORDER BY DESC(?currentLTV)
LIMIT 100
"""),
    ("Expired With Debt Contracts",
     """SELECT ?contract ?debtor ?debtorName ?totalDebt ?latePayments ?endDate ?status ?financed WHERE {
  ?contract a ex:ExpiredWithDebt .
  OPTIONAL { ?contract ex:status ?status }
  OPTIONAL { ?contract ex:endDate ?endDate }
  OPTIONAL { ?contract ex:originalLoanAmountEur ?financed }
  OPTIONAL { 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:latePaymentsCount ?latePayments .
    ?debt ex:obligor ?debtor .
    ?debtor foaf:name ?debtorName
  }
}
ORDER BY DESC(?totalDebt)
LIMIT 100
"""),
    ("Debtors & Their Vehicles",
     """SELECT ?debtor ?name ?vehicle ?brand ?model ?year ?fuelType ?engineCC ?estimatedValue WHERE {
  ?debtor ex:ownsVehicle ?vehicle .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { ?vehicle schema:brand ?brand }
  OPTIONAL { ?vehicle schema:model ?model }
  OPTIONAL { ?vehicle schema:vehicleModelDate ?year }
  OPTIONAL { ?vehicle ex:fuelType ?fuelType }
  OPTIONAL { ?vehicle ex:engineDisplacementCc ?engineCC }
  OPTIONAL { ?vehicle ex:estimatedValueEur ?estimatedValue }
}
ORDER BY ?brand ?model
LIMIT 200
"""),
    ("Multi-Contract Debtors",
     """SELECT ?debtor ?name ?numContracts ?totalDebt ?avgLTV ?location WHERE {
  ?debtor a ex:MultiContractDebtor .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { ?debtor ex:hasLocation ?loc . ?loc schema:name ?location }
  OPTIONAL {
    SELECT ?debtor (COUNT(?contract) as ?numContracts) (SUM(?debt) as ?totalDebt) (AVG(?ltv) as ?avgLTV) WHERE {
      ?debtor ex:hasContract ?contract .
      OPTIONAL { ?contract ex:definesDebt ?d . ?d ex:outstandingAmountEur ?debt }
      OPTIONAL { ?contract ex:currentLTV ?ltv }
    }
    GROUP BY ?debtor
  }
}
ORDER BY DESC(?numContracts)
LIMIT 100
"""),
    ("Multi-Vehicle Debtors",
     """SELECT ?debtor ?name ?numVehicles ?vehicles ?brands ?totalEstimatedValue WHERE {
  ?debtor a ex:MultiVehicleDebtor .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL {
    SELECT ?debtor (COUNT(?vehicle) as ?numVehicles) (GROUP_CONCAT(?brand; separator=", ") as ?brands) (SUM(?value) as ?totalEstimatedValue) WHERE {
      ?debtor ex:ownsVehicle ?vehicle .
      OPTIONAL { ?vehicle schema:brand ?brand }
      OPTIONAL { ?vehicle ex:estimatedValueEur ?value }
    }
    GROUP BY ?debtor
  }
}
ORDER BY DESC(?numVehicles)
LIMIT 100
"""),
    ("Contracts: LTV + Status",
     """SELECT ?contract ?debtor ?debtorName ?status ?curLTV ?origLTV ?financed ?totalDebt ?startDate ?endDate ?durationMonths ?businessType WHERE {
  ?contract a ex:Contract .
  OPTIONAL { ?contract ex:status ?status }
  OPTIONAL { ?contract ex:currentLTV ?curLTV }
  OPTIONAL { ?contract ex:originalLTV ?origLTV }
  OPTIONAL { ?contract ex:originalLoanAmountEur ?financed }
  OPTIONAL { ?contract ex:startDate ?startDate }
  OPTIONAL { ?contract ex:endDate ?endDate }
  OPTIONAL { ?contract ex:durationMonths ?durationMonths }
  OPTIONAL { ?contract ex:businessType ?businessType }
  OPTIONAL { 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:obligor ?debtor .
    ?debtor foaf:name ?debtorName
  }
}
ORDER BY DESC(?curLTV)
LIMIT 200
"""),
    ("Vehicles with High Estimated Value",
     """SELECT ?vehicle ?brand ?model ?year ?fuelType ?estimatedValue ?engineCC ?debtor ?debtorName WHERE {
  ?vehicle a ex:Vehicle .
  ?vehicle ex:estimatedValueEur ?estimatedValue .
  FILTER(?estimatedValue > 20000)
  OPTIONAL { ?vehicle schema:brand ?brand }
  OPTIONAL { ?vehicle schema:model ?model }
  OPTIONAL { ?vehicle schema:vehicleModelDate ?year }
  OPTIONAL { ?vehicle ex:fuelType ?fuelType }
  OPTIONAL { ?vehicle ex:engineDisplacementCc ?engineCC }
  OPTIONAL { 
    ?debtor ex:ownsVehicle ?vehicle .
    ?debtor foaf:name ?debtorName
  }
}
ORDER BY DESC(?estimatedValue)
LIMIT 100
"""),
    ("Contracts with Guarantors",
     """SELECT ?contract ?debtor ?debtorName ?numGuarantors ?hasCoTitular ?multiPerson ?financed ?totalDebt ?status WHERE {
  ?contract ex:numGuarantors ?numGuarantors .
  FILTER(?numGuarantors > 0)
  OPTIONAL { ?contract ex:hasCoTitular ?hasCoTitular }
  OPTIONAL { ?contract ex:multiPerson ?multiPerson }
  OPTIONAL { ?contract ex:status ?status }
  OPTIONAL { ?contract ex:originalLoanAmountEur ?financed }
  OPTIONAL { 
    ?contract ex:definesDebt ?debt .
    ?debt ex:outstandingAmountEur ?totalDebt .
    ?debt ex:obligor ?debtor .
    ?debtor foaf:name ?debtorName
  }
}
ORDER BY DESC(?numGuarantors)
LIMIT 100
"""),
]



def file_mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except Exception:
        return 0.0


def parse_decimal(term):
    """Return float for xsd:decimal numeric literals, else None."""
    if term is None:
        return None
    if isinstance(term, Literal):
        try:
            # rdflib Literal -> python numeric when datatype is numeric
            if term.datatype in (XSD.decimal, XSD.double, XSD.float, XSD.integer, XSD.int, XSD.long):
                return float(term)
            # fallback: try float anyway
            return float(str(term))
        except Exception:
            return None
    return None


def parse_int(term):
    f = parse_decimal(term)
    if f is None:
        return None
    try:
        return int(round(f))
    except Exception:
        return None


class KGApp(tk.Tk):
    def __init__(self):
        super().__init__()

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Treeview.Heading", font=("Arial", 10, "bold"))
        style.configure("Treeview", font=("Consolas", 10), rowheight=22)

        self.title("Debtor–Asset KG GUI")
        self.geometry("1150x720")

        self.graph = None
        self.reasoned = False

        # Progress dialog refs
        self._progress_win = None
        self._progress_bar = None
        self._progress_label = None

        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)

        self.frames = {}
        for F in (HomeFrame, QueryFrame):
            frame = F(parent=container, controller=self)
            self.frames[F.__name__] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        self.show_frame("HomeFrame")

    def show_frame(self, name: str):
        self.frames[name].tkraise()

    # ----------------------------
    # Progress window helpers
    # ----------------------------
    def _show_progress(self, text="Working..."):
        if self._progress_win is not None:
            return

        win = tk.Toplevel(self)
        win.title("Please wait")
        win.geometry("460x130")
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)

        label = ttk.Label(frm, text=text)
        label.pack(anchor="w", pady=(0, 10))

        bar = ttk.Progressbar(frm, mode="indeterminate")
        bar.pack(fill="x")
        bar.start(12)

        win.protocol("WM_DELETE_WINDOW", lambda: None)

        self._progress_win = win
        self._progress_bar = bar
        self._progress_label = label

    def _update_progress_text(self, text: str):
        if self._progress_label is not None:
            self._progress_label.config(text=text)

    def _hide_progress(self):
        if self._progress_bar is not None:
            try:
                self._progress_bar.stop()
            except Exception:
                pass
        if self._progress_win is not None:
            try:
                self._progress_win.grab_release()
            except Exception:
                pass
            self._progress_win.destroy()

        self._progress_win = None
        self._progress_bar = None
        self._progress_label = None

    # ----------------------------
    # Fast risk assignment (Option C)
    # ----------------------------
    def _assign_risk_levels(self, g: Graph):
        """
        Assign exactly ONE ex:hasRiskLevel per Contract, using precedence:
          High triggers > else Medium if LTV in [0.8, 1.2] > else Low if LTV < 0.8 > else Medium fallback.
        This is deterministic and fast.
        """

        hasRiskLevel = EX.hasRiskLevel
        High = EX.High
        Medium = EX.Medium
        Low = EX.Low

        # remove any existing risk assignments (idempotent)
        g.remove((None, hasRiskLevel, None))

        # Pull needed values in one SPARQL query
        q = """
        PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

        SELECT ?c ?curLTV ?origLTV ?dur ?status ?out ?moras WHERE {
          ?c a ex:Contract .
          OPTIONAL { ?c ex:currentLTV ?curLTV }
          OPTIONAL { ?c ex:originalLTV ?origLTV }
          OPTIONAL { ?c ex:durationMonths ?dur }
          OPTIONAL { ?c ex:status ?status }
          OPTIONAL {
            ?c ex:definesDebt ?d .
            OPTIONAL { ?d ex:outstandingAmountEur ?out }
            OPTIONAL { ?d ex:latePaymentsCount ?moras }
          }
        }
        """
        rows = list(g.query(q))

        for (c, curLTV, origLTV, dur, status, out_amt, moras) in rows:
            cur = parse_decimal(curLTV)
            orig = parse_decimal(origLTV)
            d = parse_int(dur)
            m = parse_int(moras)
            outv = parse_decimal(out_amt)
            st = str(status) if isinstance(status, Literal) else (str(status) if status is not None else "")

            # High triggers
            high = False
            if orig is not None and orig >= ORIGINAL_LTV_BUMP:
                high = True
            if d is not None and d >= DUR_HIGH_MONTHS:
                high = True
            if m is not None and m >= MORAS_HIGH:
                high = True
            if st.strip().lower() == "concluído" and outv is not None and outv > 0:
                high = True
            if cur is not None and cur >= CURRENT_LTV_HIGH:
                high = True

            if high:
                g.add((c, hasRiskLevel, High))
                continue

            # Not high: decide between low / medium based on currentLTV
            if cur is not None and cur < CURRENT_LTV_LOW:
                g.add((c, hasRiskLevel, Low))
            else:
                # medium fallback (also covers missing curLTV)
                g.add((c, hasRiskLevel, Medium))

    # ----------------------------
    # Reasoning (threaded) + caching
    # ----------------------------
    def do_reason(self):
        if not OWLRL_AVAILABLE:
            messagebox.showerror(
                "Missing dependency: owlrl",
                "OWL-RL reasoner not available.\n\nInstall it with:\n  pip install owlrl"
            )
            return

        if not os.path.exists(DAKG_TTL_PATH):
            messagebox.showerror("Missing file", f"Not found: {DAKG_TTL_PATH}")
            return
        if not os.path.exists(RISK_TTL_PATH):
            messagebox.showerror("Missing file", f"Not found: {RISK_TTL_PATH}")
            return

        # Use cache if up-to-date
        cache_ok = (
            os.path.exists(CACHED_TTL_PATH)
            and file_mtime(CACHED_TTL_PATH) >= max(file_mtime(DAKG_TTL_PATH), file_mtime(RISK_TTL_PATH))
        )

        self._show_progress("Loading knowledge graph...")

        def worker():
            try:
                g = Graph()

                if cache_ok:
                    self.after(0, lambda: self._update_progress_text("Loading cached reasoned.ttl ..."))
                    g.parse(CACHED_TTL_PATH, format="turtle")
                    triples = len(g)

                    def ok_cached():
                        self.graph = g
                        self.reasoned = True
                        self._hide_progress()
                        messagebox.showinfo("Loaded", f"Loaded cached graph.\nTriples: {triples:,}")

                    self.after(0, ok_cached)
                    return

                # Build from scratch
                self.after(0, lambda: self._update_progress_text("Loading dakg.ttl ..."))
                g.parse(DAKG_TTL_PATH, format="turtle")

                self.after(0, lambda: self._update_progress_text("Loading risk.ttl ..."))
                g.parse(RISK_TTL_PATH, format="turtle")

                self.after(0, lambda: self._update_progress_text("Assigning risk levels (fast) ..."))
                self._assign_risk_levels(g)

                self.after(0, lambda: self._update_progress_text("Running OWL-RL reasoning (fast) ..."))
                DeductiveClosure(OWLRL_Semantics).expand(g)

                self.after(0, lambda: self._update_progress_text("Persisting ontology/reasoned.ttl ..."))
                g.serialize(destination=CACHED_TTL_PATH, format="turtle")

                triples = len(g)

                def ok():
                    self.graph = g
                    self.reasoned = True
                    self._hide_progress()
                    messagebox.showinfo("Reasoning complete", f"Reasoned + saved cache.\nTriples: {triples:,}")

                self.after(0, ok)

            except Exception as e:
                err = str(e)

                def fail(err_msg=err):
                    self._hide_progress()
                    messagebox.showerror("Reasoning failed", err_msg)

                self.after(0, fail)

        threading.Thread(target=worker, daemon=True).start()

    def run_query(self, sparql: str, auto_prefix=True):
        if self.graph is None:
            raise RuntimeError("Graph not loaded. Click 'Reason' first.")

        q = sparql.strip()
        if auto_prefix and not q.lower().lstrip().startswith("prefix"):
            q = DEFAULT_PREFIXES + q

        return self.graph.query(q)


class HomeFrame(ttk.Frame):
    def __init__(self, parent, controller: KGApp):
        super().__init__(parent)
        self.controller = controller

        title = ttk.Label(self, text="Debtor–Asset Knowledge Graph", font=("Arial", 20, "bold"))
        title.pack(pady=18)

        subtitle = ttk.Label(
            self,
            text="Reason = loads dakg.ttl + risk.ttl, assigns hasRiskLevel (High/Medium/Low),\n"
                 "runs OWL-RL reasoning, and caches to ontology/reasoned.ttl.\n"
                 "Query = run SPARQL over the cached reasoned graph.",
            font=("Arial", 12),
            justify="center"
        )
        subtitle.pack(pady=8)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=26)

        ttk.Button(btn_frame, text="Reason", command=self.on_reason, width=25)\
            .grid(row=0, column=0, padx=15, ipadx=10, ipady=10)
        ttk.Button(btn_frame, text="Query", command=self.on_query, width=25)\
            .grid(row=0, column=1, padx=15, ipadx=10, ipady=10)

        self.status = ttk.Label(self, text="Status: not loaded", font=("Arial", 11))
        self.status.pack(pady=10)

        self.after(500, self.refresh_status)

    def refresh_status(self):
        if self.controller.graph is None:
            self.status.config(text="Status: not loaded (click Reason)")
        else:
            self.status.config(text=f"Status: loaded | triples={len(self.controller.graph):,}")
        self.after(1000, self.refresh_status)

    def on_reason(self):
        self.controller.do_reason()

    def on_query(self):
        self.controller.show_frame("QueryFrame")


class QueryFrame(ttk.Frame):
    def __init__(self, parent, controller: KGApp):
        super().__init__(parent)
        self.controller = controller

        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=10)

        ttk.Button(top, text="← Back", command=lambda: controller.show_frame("HomeFrame")).pack(side="left")
        ttk.Label(top, text="SPARQL Query", font=("Arial", 16, "bold")).pack(side="left", padx=15)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y", padx=(0, 10))

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="Pre-made queries", font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 8))
        for label, q in PREMADE_QUERIES:
            ttk.Button(left, text=label, width=28, command=lambda qq=q: self.load_query(qq))\
                .pack(anchor="w", pady=3)

        ttk.Label(right, text="Query editor", font=("Arial", 12, "bold")).pack(anchor="w")

        self.query_box = ScrolledText(right, height=12, wrap="word")
        self.query_box.pack(fill="x", expand=False, pady=(6, 10))

        run_row = ttk.Frame(right)
        run_row.pack(fill="x", pady=(0, 10))

        ttk.Button(run_row, text="Run", command=self.on_run).pack(side="left")

        self.auto_prefix = tk.BooleanVar(value=True)
        ttk.Checkbutton(run_row, text="Auto-prefix", variable=self.auto_prefix).pack(side="left", padx=10)

        self.info = ttk.Label(run_row, text="(Tip: click Reason first)", font=("Arial", 10))
        self.info.pack(side="left", padx=10)

        ttk.Label(right, text="Results", font=("Arial", 12, "bold")).pack(anchor="w")

        table_frame = ttk.Frame(right)
        table_frame.pack(fill="both", expand=True, pady=(6, 0))

        self.tree = ttk.Treeview(table_frame, show="headings")
        self.tree.pack(side="left", fill="both", expand=True)

        ys = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")

        # Default query
        self.load_query(PREMADE_QUERIES[5][1])

    def _pretty(self, term):
        if term is None:
            return ""
        if isinstance(term, Literal):
            return str(term)
        if isinstance(term, URIRef):
            # best effort compression
            s = str(term)
            if s.startswith(str(EX)):
                return "ex:" + s[len(str(EX)):]
            return s
        return str(term)

    def load_query(self, q: str):
        self.query_box.delete("1.0", "end")
        self.query_box.insert("1.0", q)

    def on_run(self):
        sparql = self.query_box.get("1.0", "end").strip()

        # Clear old table
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = []
        self.info.config(text="Running...")

        try:
            res = self.controller.run_query(sparql, auto_prefix=self.auto_prefix.get())
            cols = [str(v) for v in res.vars]
            self.tree["columns"] = cols

            for c in cols:
                self.tree.heading(c, text=c)
                self.tree.column(c, width=240, stretch=True)

            count = 0
            for row in res:
                count += 1
                values = [self._pretty(cell) for cell in row]
                self.tree.insert("", "end", values=values)

            self.info.config(text=f"Rows: {count}")

        except Exception as e:
            self.info.config(text="ERROR")
            messagebox.showerror("Query error", str(e))


if __name__ == "__main__":
    app = KGApp()
    app.mainloop()
