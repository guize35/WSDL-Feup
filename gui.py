import os
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText

import rdflib
from rdflib import Graph

# Optional OWL-RL reasoner
try:
    from owlrl import DeductiveClosure, OWLRL_Semantics
    OWLRL_AVAILABLE = True
except Exception:
    OWLRL_AVAILABLE = False

# ----------------------------
# Config (adjust paths if needed)
# ----------------------------
DAKG_TTL_PATH = "ontology/dakg.ttl"   # your instance data
RISK_TTL_PATH = "ontology/risk.ttl"   # your axioms/rules

# ----------------------------
# Premade queries (10)
# NOTE: prefix base must match EX in your data
# ----------------------------
PREMADE_QUERIES = [
    ("All Debtors",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>

SELECT ?debtor ?name WHERE {
  ?debtor a ex:Debtor .
  OPTIONAL { ?debtor foaf:name ?name }
}
LIMIT 100
"""),
    ("High Risk Debtors",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>

SELECT ?debtor ?name WHERE {
  ?debtor a ex:HighRiskDebtor .
  OPTIONAL { ?debtor foaf:name ?name }
}
LIMIT 100
"""),
    ("Medium Risk Debtors",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?debtor WHERE {
  ?debtor a ex:MediumRiskDebtor .
}
LIMIT 100
"""),
    ("Low Risk Debtors",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?debtor WHERE {
  ?debtor a ex:LowRiskDebtor .
}
LIMIT 100
"""),
    ("High Risk Contracts",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?contract WHERE {
  ?contract a ex:HighRiskContract .
}
LIMIT 100
"""),
    ("Expired With Debt Contracts",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?contract WHERE {
  ?contract a ex:ExpiredWithDebt .
}
LIMIT 100
"""),
    ("Debtors & Their Vehicles",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>
PREFIX schema: <https://schema.org/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>

SELECT ?debtor ?name ?vehicle ?brand ?model WHERE {
  ?debtor ex:ownsVehicle ?vehicle .
  OPTIONAL { ?debtor foaf:name ?name }
  OPTIONAL { ?vehicle schema:brand ?brand }
  OPTIONAL { ?vehicle schema:model ?model }
}
LIMIT 200
"""),
    ("Multi-Contract Debtors",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?debtor WHERE {
  ?debtor a ex:MultiContractDebtor .
}
LIMIT 100
"""),
    ("Multi-Vehicle Debtors",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?debtor WHERE {
  ?debtor a ex:MultiVehicleDebtor .
}
LIMIT 100
"""),
    ("Contracts: LTV + Status",
     """PREFIX ex: <https://invisiblecloud.example/wsdl/dakg/>

SELECT ?contract ?status ?curLTV ?origLTV WHERE {
  ?contract a ex:Contract .
  OPTIONAL { ?contract ex:status ?status }
  OPTIONAL { ?contract ex:currentLTV ?curLTV }
  OPTIONAL { ?contract ex:originalLTV ?origLTV }
}
LIMIT 200
"""),
]


class KGApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Debtor–Asset KG GUI")
        self.geometry("1100x700")

        self.graph = None
        self.reasoned = False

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

    def do_reason(self):
        # Preconditions
        if not os.path.exists(DAKG_TTL_PATH):
            messagebox.showerror("Missing file", f"Not found: {DAKG_TTL_PATH}")
            return
        if not os.path.exists(RISK_TTL_PATH):
            messagebox.showerror("Missing file", f"Not found: {RISK_TTL_PATH}")
            return
        if not OWLRL_AVAILABLE:
            messagebox.showerror(
                "Missing dependency: owlrl",
                "OWL-RL reasoner not available.\n\nInstall it with:\n  pip install owlrl"
            )
            return

        try:
            g = Graph()
            g.parse(DAKG_TTL_PATH, format="turtle")
            g.parse(RISK_TTL_PATH, format="turtle")

            # Materialize inferences
            DeductiveClosure(OWLRL_Semantics).expand(g)

            self.graph = g
            self.reasoned = True
            triples = len(g)
            messagebox.showinfo("Reasoning complete", f"Loaded + reasoned.\nTriples: {triples:,}")
        except Exception as e:
            messagebox.showerror("Reasoning failed", str(e))

    def run_query(self, sparql: str):
        if self.graph is None:
            raise RuntimeError("Graph not loaded. Click 'Reason' first.")
        return self.graph.query(sparql)


class HomeFrame(ttk.Frame):
    def __init__(self, parent, controller: KGApp):
        super().__init__(parent)
        self.controller = controller

        title = ttk.Label(self, text="Debtor–Asset Knowledge Graph", font=("Arial", 20, "bold"))
        title.pack(pady=20)

        subtitle = ttk.Label(
            self,
            text="1) Click Reason to load dakg.ttl + risk.ttl and materialize inferred triples.\n"
                 "2) Click Query to run SPARQL queries over the reasoned graph.",
            font=("Arial", 12),
            justify="center"
        )
        subtitle.pack(pady=10)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=30)

        reason_btn = ttk.Button(btn_frame, text="Reason", command=self.on_reason, width=25)
        reason_btn.grid(row=0, column=0, padx=15, ipadx=10, ipady=10)

        query_btn = ttk.Button(btn_frame, text="Query", command=self.on_query, width=25)
        query_btn.grid(row=0, column=1, padx=15, ipadx=10, ipady=10)

        self.status = ttk.Label(self, text="Status: not loaded", font=("Arial", 11))
        self.status.pack(pady=10)

        self.after(500, self.refresh_status)

    def refresh_status(self):
        if self.controller.graph is None:
            self.status.config(text="Status: not loaded (click Reason)")
        else:
            self.status.config(
                text=f"Status: loaded | reasoned={self.controller.reasoned} | triples={len(self.controller.graph):,}"
            )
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

        back_btn = ttk.Button(top, text="← Back", command=lambda: controller.show_frame("HomeFrame"))
        back_btn.pack(side="left")

        ttk.Label(top, text="SPARQL Query", font=("Arial", 16, "bold")).pack(side="left", padx=15)

        # Layout: left for presets, right for editor/results
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y", padx=(0, 10))

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="Pre-made queries", font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 8))

        for label, q in PREMADE_QUERIES:
            b = ttk.Button(left, text=label, width=28, command=lambda qq=q: self.load_query(qq))
            b.pack(anchor="w", pady=3)

        ttk.Label(right, text="Query editor", font=("Arial", 12, "bold")).pack(anchor="w")

        self.query_box = ScrolledText(right, height=12, wrap="word")
        self.query_box.pack(fill="x", expand=False, pady=(6, 10))

        run_row = ttk.Frame(right)
        run_row.pack(fill="x", pady=(0, 10))

        run_btn = ttk.Button(run_row, text="Run", command=self.on_run)
        run_btn.pack(side="left")

        self.info = ttk.Label(run_row, text="(Tip: click Reason first on the home screen)", font=("Arial", 10))
        self.info.pack(side="left", padx=10)

        ttk.Label(right, text="Results", font=("Arial", 12, "bold")).pack(anchor="w")

        self.results = ScrolledText(right, height=18, wrap="none")
        self.results.pack(fill="both", expand=True, pady=(6, 0))

        # load a default query
        self.load_query(PREMADE_QUERIES[1][1])

    def load_query(self, q: str):
        self.query_box.delete("1.0", "end")
        self.query_box.insert("1.0", q)

    def on_run(self):
        sparql = self.query_box.get("1.0", "end").strip()
        self.results.delete("1.0", "end")

        try:
            res = self.controller.run_query(sparql)

            # Pretty print results
            vars_ = [str(v) for v in res.vars]
            self.results.insert("end", " | ".join(vars_) + "\n")
            self.results.insert("end", "-" * (len(" | ".join(vars_)) + 20) + "\n")

            count = 0
            for row in res:
                count += 1
                line = []
                for cell in row:
                    if cell is None:
                        line.append("")
                    else:
                        line.append(str(cell))
                self.results.insert("end", " | ".join(line) + "\n")

            self.results.insert("end", f"\nRows: {count}\n")
        except Exception as e:
            self.results.insert("end", f"ERROR:\n{e}\n")


if __name__ == "__main__":
    app = KGApp()
    app.mainloop()
