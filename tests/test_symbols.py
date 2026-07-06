from papermentor.tools.symbols import harvest_symbols

EQUATIONS = [
    {"id": "1", "latex": r"\mathcal{F}_t = \sigma(x_1, \dots, x_t)"},
    {"id": "2", "latex": r"\mathbb{E}[f(\theta) \mid \mathcal{F}_t] \le \frac{C}{t}"},
    {"id": "3", "latex": r"\theta_{t+1} = \theta_t - \eta \nabla f(\theta_t)"},
    {"id": "4", "latex": r"\mathcal{F}_t \subseteq \mathcal{F}_{t+1}, \quad \theta \in \Theta"},
]


def test_harvest_keeps_symbols_in_multiple_equations():
    symbols = {s["symbol"]: s for s in harvest_symbols(EQUATIONS)}
    assert r"\mathcal{F}" in symbols
    assert symbols[r"\mathcal{F}"]["equation_count"] == 3
    assert symbols[r"\mathcal{F}"]["first_equation_id"] == "1"
    assert r"\theta" in symbols


def test_harvest_excludes_structural_commands():
    symbols = {s["symbol"] for s in harvest_symbols(EQUATIONS, min_equations=1)}
    assert r"\frac" not in symbols
    assert r"\quad" not in symbols
    assert r"\dots" not in symbols


def test_harvest_drops_one_off_symbols_by_default():
    symbols = {s["symbol"] for s in harvest_symbols(EQUATIONS)}
    assert r"\eta" not in symbols  # appears in only one equation


def test_harvest_attributes_section():
    sections = [{"id": "1", "title": "Filtration Setup", "raw_text": r"define \mathcal{F} here"}]
    symbols = {s["symbol"]: s for s in harvest_symbols(EQUATIONS, sections)}
    assert symbols[r"\mathcal{F}"]["section"] == "Filtration Setup"


def test_harvest_empty_equations():
    assert harvest_symbols([]) == []
