from papermentor.qc.validators.latex import LatexValidator

QC_PROFILES: dict[str, list] = {
    "default": [LatexValidator()],
    # Future (Feature 2 / semantic QC): "proof", "theorem" profiles with
    # semantic validators (MathematicalCoverageValidator, etc.) plug in here.
}
