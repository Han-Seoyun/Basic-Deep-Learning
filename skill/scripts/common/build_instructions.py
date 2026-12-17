"""Build explicit common + course instruction bundles without API calls."""
import argparse
import hashlib
import json
from pathlib import Path

COMMON_DOCS = ('guide.md', 'scientific-evidence.md','report-format.md',
               'scientific-writing.md','visualization.md','upstream-adaptation.md',
               'reproduction.md','source-adaptation.md')
PROFILES = {'deep-learning': ('references/deep', ('guide.md','screening.md','writing.md',
            'evidence.md','readiness.md','experiment_workflow.md','pipeline-audit.md'))}

OUTPUT_LANGUAGE_DIRECTIVES = {
    'English': (
        'The complete report must be written in clear academic English. '
        'Write every title, heading, paragraph, table entry, figure caption, and reference entry in English. '
        'Retain chemical identifiers, protein names, units, URLs, and DOI strings exactly when needed.'
    ),
    'Korean': (
        'The complete report must be written in clear academic Korean, while retaining chemical identifiers, '
        'protein names, units, URLs, and DOI strings exactly when needed.'
    ),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_bundle(course, *, include_fentanyl=False, skills_root=None, output_language=None):
    if course not in PROFILES:
        raise ValueError(f'Unknown course: {course}')
    if include_fentanyl:
        raise ValueError('Only the DHODH course is packaged')
    if output_language is not None and output_language not in OUTPUT_LANGUAGE_DIRECTIVES:
        raise ValueError(f'Unsupported output language: {output_language}')
    root = (Path(skills_root) if skills_root else Path(__file__).resolve().parents[2]).resolve()
    profile_name, course_docs = PROFILES[course]
    document_paths = [root / 'SKILL.md'] + [root / 'references/common' / name for name in COMMON_DOCS]
    document_paths += [root / profile_name / name for name in course_docs]
    if course == 'deep-learning':
        document_paths += [root / 'references/보고서작성_공통.md', root / 'references/딥러닝_보고서작성.md', root / 'references/figures.md']
    instructions, hashes = [], {}
    for path in document_paths:
        if not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError(f'Missing or invalid instruction file: {path}')
        relative = path.relative_to(root).as_posix()
        hashes[relative] = digest(path)
        instructions.append(f'FILE: {relative}\n{path.read_text(encoding="utf-8")}')
    for folder in (root / 'scripts', root / 'assets'):
        for path in sorted(folder.rglob('*')):
            relative = path.relative_to(folder)
            if path.is_file() and not any(part.startswith('.') or part == '__pycache__'
                                          for part in relative.parts):
                if path.suffix in {'.py', '.txt', '.json'}:
                    if not path.resolve().is_relative_to(root):
                        raise ValueError(f'Invalid resource: {path}')
                    hashes[path.relative_to(root).as_posix()] = digest(path)
    if output_language:
        instructions.append('OUTPUT LANGUAGE OVERRIDE\n' + OUTPUT_LANGUAGE_DIRECTIVES[output_language])
    return {'schema_version': 1, 'course': course, 'output_language': output_language,
            'instructions': '\n\n'.join(instructions), 'hashes': hashes,
            'instruction_files': [p.relative_to(root).as_posix() for p in document_paths]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--course', required=True, choices=PROFILES)
    parser.add_argument('--include-fentanyl', action='store_true')
    parser.add_argument('--output-language', choices=OUTPUT_LANGUAGE_DIRECTIVES)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = build_bundle(args.course, include_fentanyl=args.include_fentanyl,
                              output_language=args.output_language)
    except ValueError as error:
        parser.error(str(error))
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as output:
            output.write(payload)
        print(args.output.resolve())
    else:
        print(payload)


if __name__ == '__main__':
    main()
