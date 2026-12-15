import sys, json, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, 'tools')
from ggbh.bridge import cmd as c


def attrs(f):
    return [(a['base'], a['value']) for a in (c('attrs', {'match': f}).get('data', {}).get('attrs') or [])][:1]


def click_path(path, wait=1.0):
    r = c('ui_click', {'path': path})
    print('click', path[-40:], r.get('status'), r.get('error'))
    time.sleep(wait)
    return r


r = c('ui_click', {'text': '与天劫殊死一搏'})
print('fight trib', r.get('status'), r.get('error'))
time.sleep(2.0)
d = c('battle_diag').get('data', {})
print('battle', d.get('isBattle'))
if d.get('isBattle'):
    c('ui_click', {'text': '开始战斗'}); time.sleep(1.5)
    time.sleep(0.5)
    for i in range(70):
        c('battle_skill', {'type': 1 if i % 2 == 0 else 2})
        time.sleep(0.45)
        if i % 4 == 3 and not c('battle_diag').get('data', {}).get('isBattle'):
            print('battle ended', i); break
time.sleep(1.5)
# advance story: click any 离开 / 确定 / btnNext / options
for i in range(30):
    snap = c('ui_snapshot', None)
    btn = None
    for u in snap.get('data', {}).get('uis', []):
        for e in u.get('elements', []):
            t = (e.get('text') or '').replace(' ', '')
            if e.get('active') and e.get('interactable') and e.get('kind') == 'button' and t in ('离开', '确定', '确 定', '继续'):
                btn = e; break
        if btn: break
    if not btn:
        for u in snap.get('data', {}).get('uis', []):
            for e in u.get('elements', []):
                if e.get('active') and e.get('kind') == 'button' and e.get('path') in ('Root/G:btnOK', 'Root/Button/G:goOK/G:btnOK'):
                    btn = e; break
            if btn: break
    if btn:
        c('ui_click', {'path': btn.get('path')}); time.sleep(1.2); continue
    d = c('dialogue_state').get('data', {})
    if d.get('active'):
        vis = d.get('visibleTexts') or []
        if vis:
            c('dialogue_option', {'index': 0}); time.sleep(1.1); continue
        c('ui_click', {'path': 'G:btnNext'}); time.sleep(0.9); continue
    break
print('gradeID', attrs('gradeID'), 'exp', attrs('exp'))
for q in (c('probe_quests').get('data', {}).get('quests') or []):
    print('Q', q.get('title'), q.get('curValue'), '/', q.get('maxValue'))
for u in (c('ui_list').get('data', {}).get('uis') or []):
    if u.get('active'):
        print('UI', u.get('uiName'), str(u.get('texts'))[:110])
