#!/usr/bin/env python3
"""Publishes prepared pages once an app is released on the App Store.

Each folder in _pending/ (not served: Jekyll skips underscore folders) has a launch.json naming an
App Store ID and a device that must be listed for it (for example "iPhone"). When Apple's public
lookup shows that device, the prepared pages are copied into the site, the blog post is dated and
listed, the small edits in launch.json are applied, and the folder is removed.

Usage: python3 scripts/publish_on_release.py [--force] [--root PATH]
"""
import argparse
import json
import shutil
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publish_scheduled import prepend_card, pretty_date, update_home_preview  # noqa: E402


def released(app_id, device):
    url = f'https://itunes.apple.com/lookup?id={app_id}&country=us&entity=software'
    with urllib.request.urlopen(url, timeout=30) as resp:
        results = json.load(resp).get('results') or []
    if not results:
        return False
    return any(d.startswith(device) for d in results[0].get('supportedDevices', []))


def publish(root, folder, cfg):
    today = datetime.now(ZoneInfo('America/New_York')).strftime('%Y-%m-%d')
    for rel in cfg.get('files', []):
        shutil.copyfile(folder / rel, root / rel)
        print(f'  updated {rel}')

    blog = cfg.get('blog')
    if blog:
        text = (folder / blog['file']).read_text(encoding='utf-8').replace('{{DATE}}', pretty_date(today))
        (root / blog['file']).write_text(text, encoding='utf-8')
        meta = {'slug': blog['slug'], 'title': blog['title'], 'summary': blog['summary'], 'publish': today}
        prepend_card(root / 'blog' / 'index.html', meta)
        print(f'  posted {blog["file"]}')

    for rep in cfg.get('replacements', []):
        path = root / rep['file']
        text = path.read_text(encoding='utf-8')
        if rep['old'] in text:
            path.write_text(text.replace(rep['old'], rep['new']), encoding='utf-8')
            print(f'  edited {rep["file"]}')
        else:
            print(f'  WARNING: text to replace not found in {rep["file"]}; left as is')

    # after the card is added, so the home page shows the new post
    if blog:
        update_home_preview(root / 'blog' / 'index.html', root / 'index.html')
    shutil.rmtree(folder)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true', help='publish without checking the App Store (testing)')
    ap.add_argument('--root', default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    root = Path(args.root)

    configs = sorted((root / '_pending').glob('*/launch.json'))
    if not configs:
        print('Nothing waiting for a release.')
        return
    for cfg_path in configs:
        folder = cfg_path.parent
        cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
        try:
            ready = args.force or released(cfg['app_id'], cfg['require_device'])
        except Exception as e:
            print(f'{folder.name}: could not check the App Store ({e}); will try again')
            continue
        if not ready:
            print(f'{folder.name}: waiting for {cfg["require_device"]} to be listed')
            continue
        print(f'{folder.name}: released, publishing')
        publish(root, folder, cfg)
        # tells the workflow to rebuild the contact file and screenshots
        (root / '.released').write_text('yes\n', encoding='utf-8')


if __name__ == '__main__':
    main()
