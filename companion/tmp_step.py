import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, 'tools')
from ggbh.bridge import cmd as c

# find the '陷入瓶颈' panel and its OK button
for u in c('ui_snapshot', None).get('data', {}).get('uis', []):
    els = u.get('elements', [])
    texts = u.get('texts') or []
    if any('陷入瓶颈' in (t or '') for t in texts) or any('陷入瓶颈' in (e.get('text') or '') for e in els):
        for e in els:
            print('el', e.get('kind'), e.get('active'), repr((e.get('text') or '')[:16]), e.get('name'), '|', (e.get('path') or '')[:80])
            if e.get('kind') == 'button' and (e.get('text') or '') == '确定' and e.get('active'):
                c('ui_click', {'path': e.get('path')})
                print('clicked ok')
        break
time.sleep(1.2)
# click 修为 button (5976/5976)
for u in c('ui_snapshot', None).get('data', {}).get('uis', []):
    for e in u.get('elements', []):
        if e.get('kind') == 'button' and '5976' in (e.get('text') or ''):
            print('btn', e.get('text'), '|', e.get('path')[:90])
            r = c('ui_click', {'path': e.get('path')})
            print('click', r.get('status'), r.get('error'))
time.sleep(1.5)
for u in (c('ui_list').get('data', {}).get('uis') or []):
    if u.get('active'):
        print('UI', str(u.get('texts'))[:140])
