"""Optional DepMap 22Q2 source refresh, using pyreadr 0.5.9 and the archived RDA files."""
import argparse
import hashlib
import json
from pathlib import Path
import pyreadr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path,help='Directory with the two downloaded RDA files')
    folder = parser.parse_args().folder
    source = json.loads((Path(__file__).resolve().parents[4]/'experiment/aml_public/summary.json').read_bytes())['source']
    for filename,checksum in source['downloaded_rda_md5'].items():
        path = folder / filename
        with path.open('rb') as f:
            if hashlib.file_digest(f,'md5').hexdigest()!=checksum:
                raise ValueError(f'Different release: {filename}')
        frame, = pyreadr.read_r(str(path)).values()
        if filename.startswith('crispr'):
            frame = frame.loc[frame['gene_name'].eq('DHODH')].copy()
            if frame.depmap_id.nunique()!=1086 or len(frame)!=1086:
                raise ValueError('Unexpected DHODH slice')
            frame['entrez_id'] = frame.entrez_id.astype(int)
            name = 'dhodh_22Q2.csv'
        else:
            name = 'metadata_22Q2.csv'
        frame.to_csv(folder/name,index=False)
        del frame


if __name__=='__main__':
    main()

