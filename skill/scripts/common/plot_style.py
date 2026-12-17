"""Scoped report plotting and source-traceable PDF/PNG/SVG export."""
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform

COLORS = ('#0072B2', '#D55E00', '#009E73', '#CC79A7', '#333333')


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def select_report_font(*, require_korean=True):
    from matplotlib import font_manager
    available = {font.name for font in font_manager.fontManager.ttflist}
    candidates = ('Noto Sans CJK KR', 'Noto Sans KR', 'Malgun Gothic', 'AppleGothic')
    font = next((name for name in candidates if name in available), None)
    if not font and require_korean:
        raise RuntimeError('Install a Korean font or explicitly use require_korean=False')
    return font or 'DejaVu Sans'


@contextmanager
def report_style(*, require_korean=True):
    import matplotlib as mpl
    from cycler import cycler

    font = select_report_font(require_korean=require_korean)
    with mpl.rc_context({
        'font.family': font, 'font.size': 9, 'axes.labelsize': 9,
        'axes.titlesize': 10, 'legend.fontsize': 8, 'axes.unicode_minus': True,
        'figure.facecolor': 'white', 'axes.facecolor': 'white',
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.prop_cycle': cycler(color=COLORS), 'grid.alpha': 0.2,
        'pdf.fonttype': 42, 'ps.fonttype': 42, 'svg.fonttype': 'none',
        'savefig.facecolor': 'white', 'savefig.transparent': False,
    }):
        yield font


def export_figure(fig, stem, *, sources, provenance, formats=('png', 'pdf'), dpi=300):
    """Export a new figure plus a JSON sidecar; never overwrite existing outputs.

    Provide figure_id, purpose, units, n, transformations, missing_data,
    uncertainty, seed, and font in provenance. Values may be null if inapplicable.
    The sidecar records review as pending; this function cannot validate science.
    """
    required = {'figure_id', 'purpose', 'units', 'n', 'transformations',
                'missing_data', 'uncertainty', 'seed', 'font'}
    missing = required - provenance.keys()
    if missing:
        raise ValueError('Missing provenance fields: ' + ', '.join(sorted(missing)))
    if not formats or len(set(formats)) != len(formats) or set(formats) - {'png', 'pdf', 'svg'}:
        raise ValueError('Choose unique PNG, PDF, and/or SVG formats')
    if dpi <= 0:
        raise ValueError('DPI must be positive')
    source_files = []
    for source in sources:
        path = Path(source).resolve(strict=True)
        if not path.is_file():
            raise ValueError(f'Not a source file: {path}')
        source_files.append({'path': str(path), 'sha256': sha256(path)})
    if not source_files:
        raise ValueError('At least one actual source file is required')
    titles = ([fig._suptitle.get_text()] if fig._suptitle is not None else [])
    titles += [ax.get_title() for ax in fig.axes if ax.get_visible()]
    titles = [title.strip() for title in titles if title.strip()]
    if not titles:
        raise ValueError('Add a concise academic figure title before export')
    stem = Path(stem)
    outputs = [stem.parent / (stem.name + '.' + fmt) for fmt in formats]
    manifest_path = stem.parent / (stem.name + '.figure.json')
    if any(path.exists() for path in outputs + [manifest_path]):
        raise FileExistsError('Choose a new output stem; figure files already exist')
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    versions = {'python': platform.python_version()}
    for package in ('matplotlib', 'numpy', 'pandas'):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    # Validate JSON serializability before creating any figure output.
    report = {'schema_version': 1, 'provenance': provenance, 'sources': source_files,
              'software': versions, 'dpi': dpi, 'size_inches': fig.get_size_inches().tolist(),
              'outputs': [], 'titles': titles, 'visual_review': 'pending'}
    json.dumps(report, ensure_ascii=False)
    for path, fmt in zip(outputs, formats):
        fig.savefig(path, format=fmt, dpi=dpi, facecolor='white',
                    transparent=False, bbox_inches=None)
        report['outputs'].append({'path': str(path.resolve()), 'sha256': sha256(path)})
    with manifest_path.open('x', encoding='utf-8') as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
    return report
