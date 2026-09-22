"""Create a fresh combined CSV using the user-confirmed identity alias."""

import argparse
import csv
import hashlib
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', required=True, type=Path)
    parser.add_argument('--output-file', required=True, type=Path)
    args = parser.parse_args()
    names = ('health-v1-2025.csv', 'health-v1-2025（标注者2）.csv',
             'health-v1-2025-annotator-3.csv', 'health-v1-2025-annotator-4.csv')
    fields = ['repo', 'period', 'expert_level', 'confidence', 'reason', 'annotator']
    rows, hashes, changed, seen = [], {}, 0, set()
    for index, name in enumerate(names):
        path = args.source_dir / name
        hashes[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != fields:
                raise ValueError('unexpected source header')
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError('invalid source row')
                if index == 1 and row['annotator'] == 'A':
                    row['annotator'] = '标注者2'
                    changed += 1
                key = (row['repo'], row['period'], row['annotator'])
                if key in seen:
                    raise ValueError('duplicate identity after normalization')
                seen.add(key)
                rows.append(row)
    if len(rows) != 186 or changed != 3:
        raise ValueError('source version differs from reviewed inputs')
    args.output_file.parent.mkdir(parents=True, exist_ok=True)
    with args.output_file.open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == h for p, h in hashes.items())
    print(f'Combined {len(rows)} rows; normalized {changed} aliases; source hashes unchanged.')


if __name__ == '__main__':
    main()
