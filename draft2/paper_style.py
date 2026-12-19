"""One figure style for the whole paper. Every figure script should start with:

    from paper_style import plt, COLORS, use, finish, dummy_stamp
    use()

Times New Roman (falls back to Liberation Serif / DejaVu Serif), matching the 12pt TNR body text.
Figures are sized for a single text column (6.5 in wide) and saved at 300 dpi on white.
Colors: one navy for the main data, one red for the highlight / fitted line, greys for everything else.
Copy this file next to your own script (or add draft2/ to sys.path) to reuse it.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {
    "main": "#1f3b73",    # navy: data points, bars, the series that matters
    "accent": "#c0392b",  # red: fitted line, the one thing to look at
    "second": "#7f8fa6",  # slate: a comparison group
    "ink": "#111111",     # titles, labels
    "muted": "#6b6b6b",   # axis text, notes
    "rule": "#bdbdbd",    # zero lines, reference lines
    "grid": "#e8e8e8",
}
WIDTH = 6.5  # inches, one text column


def use():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelsize": 10,
        "axes.labelcolor": COLORS["ink"],
        "axes.edgecolor": COLORS["muted"],
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "axes.prop_cycle": matplotlib.cycler(color=[COLORS["main"], COLORS["accent"], COLORS["second"]]),
        "xtick.color": COLORS["muted"],
        "ytick.color": COLORS["muted"],
        "xtick.labelcolor": COLORS["ink"],
        "ytick.labelcolor": COLORS["ink"],
        "legend.frameon": False,
        "legend.fontsize": 9,
        "figure.dpi": 100,
        "savefig.dpi": 300,
        "savefig.facecolor": "white",
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.08,
    })


def ref_line(ax, x=None, y=None):
    """Dashed grey reference line (zero, parity)."""
    if x is not None:
        ax.axvline(x, color=COLORS["rule"], lw=0.9, ls="--", zorder=1)
    if y is not None:
        ax.axhline(y, color=COLORS["rule"], lw=0.9, ls="--", zorder=1)


def dummy_stamp(ax, text="DUMMY PPR"):
    """Watermark for figures built from placeholder data."""
    ax.text(0.5, 0.5, text, transform=ax.transAxes, ha="center", va="center", fontsize=38,
            color=COLORS["accent"], alpha=0.16, rotation=20, zorder=0)


def finish(fig, path, title=None, note=None):
    """Exhibit title above, source/note in small grey text below, then save."""
    if title:
        fig.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=COLORS["ink"])
    if note:
        fig.text(0.01, -0.02, note, ha="left", va="top", fontsize=8, color=COLORS["muted"], wrap=True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
