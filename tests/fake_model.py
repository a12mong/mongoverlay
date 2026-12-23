"""Stands in for `claude`, `agy` and `gemini-api` in the tests: it talks like them, but answers at once and always the same.

    python fake_model.py claude|agy|gemini MODE ...        MODE: ok, slow, login, limit, silent, nonsense, none, api, both, cut, busy, small
"""
import json
import sys
import time

GUIDE = {'title': 'แหวนต้านทานแบบประหยัด', 'author': 'Somebody', 'patch': '1.0', 'bases': ['Sapphire Ring'], 'item_level': 82, 'mods': ['+# to maximum Life', '+#% to Fire Resistance'],
         'steps': [{'do': 'ทำให้เป็น Magic ที่มี life', 'uses': ['Orb of Transmutation (Perfect)'], 'fails': 'ทิ้งแล้วเริ่มใหม่', 'at': '0:33'},
                   {'do': 'เติม mod ที่ขาด', 'uses': ['Orb of Exaltation', 'Omen of Sinistral Exaltation'], 'fails': '', 'at': '2:05'}],
         'stops': ['ได้ 4 mod ดีแล้วให้ขาย'], 'notes': 'ห้ามใช้ Vaal Orb'}


def say(event):
    sys.stdout.write(json.dumps(event, ensure_ascii=False) + '\n')
    sys.stdout.flush()


def gemini(kind, **more):
    say({'data': {'event_type': kind, **more}})


def main(tool, mode):
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[3:5] == ['auth', 'status']:
        key = {'api': '/login managed key', 'both': 'ANTHROPIC_API_KEY'}.get(mode)
        say({'loggedIn': mode != 'login', 'subscriptionType': None if mode in ('login', 'api') else 'max', **({'apiKeySource': key} if key else {})})
        return 0
    asked = sys.stdin.buffer.read().decode('utf-8')
    if tool == 'agy':
        asked = json.loads(asked)['message']['content']
    elif tool == 'gemini':
        assert sys.argv[3:6] == ['generate', '--body', '@-'], sys.argv
        body = json.loads(asked)
        asked = ''.join(p.get('text', '') for p in body['input'])
        if mode == 'busy' or mode == 'small' and 'lite' not in body['model']:           # as it was on an evening in December: sometimes in the middle of an answer
            gemini('step.delta', index=1, delta={'type': 'text', 'text': 'Here'})
            sys.stderr.write(json.dumps({'error': {'code': 'service_unavailable'}, 'message': body['model'] + ' is currently experiencing high demand.', 'status_code': 503}, indent=2))
            return 1
    if mode == 'silent':
        sys.stderr.write('something broke')
        return 1
    if mode in ('login', 'limit'):
        text = {'login': 'Invalid API key · Please run /login', 'limit': 'You have hit your usage limit'}[mode]
        if tool == 'gemini':            # it says why on the other channel, and by its exit code
            sys.stderr.write({'login': 'Error: No credential', 'limit': '{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}'}[mode])
            return 3 if mode == 'login' else 1
        say({'type': 'result', 'subtype': 'success', 'is_error': True, 'result': text} if tool == 'claude' else {'event': 'result', 'result': {'status': 'ERROR', 'error': text}})
        return 1
    answer = {'nonsense': 'I would rather talk about the weather.', 'none': json.dumps({'guides': [], 'problem': 'เปิดคลิปไม่ได้'})}.get(mode) or \
        'Here it is:\n```json\n' + json.dumps({'guides': [dict(GUIDE, notes=GUIDE['notes'] + f'\n{len(asked)}')], 'problem': ''}, ensure_ascii=False) + '\n```'
    if tool == 'gemini':
        gemini('interaction.created', interaction={'status': 'in_progress'})
        gemini('step.delta', index=0, delta={'type': 'thought_summary', 'content': {'type': 'text', 'text': 'I look at the {video}'}})
        for n in range(0, len(answer), 200):
            if mode == 'cut' and n:         # too long for one answer: the rest comes as another one
                gemini('interaction.completed', interaction={'status': 'requires_continuation'})
            gemini('step.delta', index=1, delta={'type': 'text', 'text': answer[n:n + 200]})
            time.sleep(30 if mode == 'slow' else 0)
        gemini('interaction.completed', interaction={'status': 'completed'})
        return 0
    say({'type': 'system', 'subtype': 'init'} if tool == 'claude' else {'event': 'init', 'init': {'tools': []}})
    for n in range(0, len(answer), 200):
        piece = answer[n:n + 200]
        say({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': piece}}} if tool == 'claude' else {'event': 'step_update', 'step_update': {'text_delta': piece}})
        time.sleep(30 if mode == 'slow' else 0)
    say({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': answer} if tool == 'claude' else {'event': 'result', 'result': {'status': 'SUCCESS', 'response': answer}})
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
