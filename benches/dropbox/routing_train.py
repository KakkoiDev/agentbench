"""Training requests for a routing classifier (2026-12-02: fine-tuning Laya to route mini's requests). Varied
templates in English, Japanese and French, labelled 'tools' or 'chat'. None of them is one of the 53 tuning requests
(routing.py) or the 48 held-out ones (routing_holdout.py): those stay tests. `python3 routing_train.py OUT.jsonl`
writes Laya's training format ({state, questions, expected})."""
import itertools
import json
import random
import sys

rnd = random.Random(7)

OWN = ['notes', 'files', 'photos', 'receipts', 'recipes', 'documents', 'lists', 'bookmarks', 'drawings', 'voice memos']
WHEN = ['last week', 'yesterday', 'in March', 'from the trip', 'this morning', 'last year', 'from the meeting']
TOPIC = ['the bathroom renovation', 'the school trip', 'our wedding', 'the new car', 'the dentist', 'grandpa\'s birthday',
         'the camping weekend', 'the tax return', 'the garden', 'the piano lessons']
PLACE = ['Nagoya', 'Lyon', 'Fukuoka', 'Marseille', 'Sapporo', 'Bordeaux', 'Kobe', 'Nantes']

tools_en = []
tools_en += [f'what did we decide in my {o} about {t}?' for o, t in zip(itertools.cycle(['notes', 'documents']), TOPIC)]
tools_en += [f'find the {o} I saved {w}' for o, w in zip(OWN, itertools.cycle(WHEN))]
tools_en += [f'can you look through my {o} for anything about {t}?' for o, t in zip(OWN[:6], TOPIC[3:])]
tools_en += [f'make a list of everything we need for {t} and keep it with my other lists' for t in TOPIC[:5]]
tools_en += [f'sort the {o} {w} into folders' for o, w in zip(['photos', 'scans', 'receipts', 'pdfs'], WHEN)]
tools_en += [f'how much did I spend on {x} according to my receipts?' for x in ['groceries', 'fuel', 'books', 'eating out']]
tools_en += [f'is it going to snow in {p} this weekend?' for p in PLACE[:4]]
tools_en += [f'what time does the last train to {p} leave tonight?' for p in PLACE[4:]]
tools_en += [f'how much does a {x} cost right now?' for x in ['used Prius', 'flight to Taipei', 'PS6', 'kilo of rice']]
tools_en += [f'is the {x} open on public holidays?' for x in ['post office downstairs', 'library', 'city pool', 'museum']]
tools_en += ['what are the headlines this morning?', 'did the Giants win yesterday?', 'when is the next full moon?',
             'any good concerts in Tokyo this month?', 'what is the exchange rate for dollars today?']
tools_en += [f'draw {x}' for x in ['a dragon reading a book', 'our logo in blue', 'a sunset over the sea', 'a cute robot']]
tools_en += [f'make {x}' for x in ['a jingle for our podcast', 'some lo-fi music for studying', 'a 10 minute rain soundscape']]
tools_en += [f'add "{x}" to our todo list' for x in ['pay the rent', 'call the plumber', 'buy a gift', 'renew passport']]
tools_en += [f'mark "{x}" as done' for x in ['book flights', 'clean the car']]
tools_en += ['put a new step "get quotes" on the plan', 'update the flow chart with the approval step',
             'make the chat font a bit bigger', 'the dark mode colours look off, fix them', 'add a button to export chats']

chat_en = []
chat_en += [f'what is the capital of {x}?' for x in ['Australia', 'Morocco', 'Peru', 'Norway']]
chat_en += [f'how do you say "{x}" in {l}?' for x, l in [('good night', 'Japanese'), ('where is the station', 'French'),
                                                       ('I am sorry', 'Korean'), ('happy new year', 'Spanish')]]
chat_en += [f'write a {x}' for x in ['thank-you note for my teacher', 'haiku about rain', 'short toast for a wedding',
                                     'polite reminder about tomorrow\'s meeting']]
chat_en += [f'explain {x} like I am ten' for x in ['inflation', 'how vaccines work', 'black holes', 'why the sky is blue']]
chat_en += [f'what is {a} times {b}?' for a, b in [(17, 23), (125, 8), (64, 12)]]
chat_en += ['if a train leaves at 9:40 and the trip takes 2h35, when does it arrive?',
            'what day of the week was 1 January 2000?', 'convert 30 degrees Celsius to Fahrenheit']
chat_en += [f'any tips for {x}?' for x in ['sleeping better', 'learning kanji', 'a job interview', 'cooking rice']]
chat_en += [f'give me ideas for {x}' for x in ['a team lunch', 'a quiet weekend', 'a kid\'s birthday party']]
chat_en += ['hi!', 'how are you doing today?', 'thank you so much', 'ok, sounds good', 'haha that\'s funny',
            'good night everyone', 'nice, thanks mini']
chat_en += [f'make this sound more polite: "{x}"' for x in ['Fix it now.', 'You are late again.', 'Answer me.']]
chat_en += [f'translate to Japanese: "{x}"' for x in ['See you next week', 'The meeting moved to Friday']]
chat_en += ['is coffee bad for you?', 'what is the difference between a virus and bacteria?',
            'who wrote Les Misérables?', 'how many legs does a spider have?', 'what does "deadline" mean?']

tools_ja = ['先月のメモを見せて', '旅行の写真を整理して', '保存したレシピを探して', '買い物リストに卵を追加して',
            '明日の大阪の天気は？', '今日の円ドルレートは？', '駅前のスーパーは何時まで？', '昨日の試合の結果は？',
            '犬のイラストを描いて', '勉強用のBGMを作って', 'タスクに「歯医者に電話」を追加して', 'この間アップした書類を要約して',
            '家計簿の今月の合計を出して', '会議の議事録をフォルダに保存して', 'チャットの文字を大きくして']
chat_ja = ['こんにちは', 'おやすみなさい', 'ありがとうございます！', '日本で一番高い山は？', '「お疲れ様」を英語で言うと？',
           'お礼のメッセージを書いて', '光合成を簡単に説明して', '12かける15は？', '眠れない時のコツは？', '週末のおすすめの過ごし方は？',
           'この文をもっと丁寧にして：「早く送って」', '俳句を一つ作って']
tools_fr = ['retrouve mes notes sur le déménagement', 'range les photos du voyage par date', 'ajoute du pain à la liste de courses',
            'quel temps fera-t-il à Lyon ce week-end ?', 'le musée est-il ouvert le lundi ?', 'combien coûte un billet pour Nice ?',
            'dessine un chat qui dort', 'compose une petite musique calme', 'ajoute « payer le loyer » à nos tâches',
            "qu'est-ce qu'il y a dans le document que j'ai partagé hier ?", 'résume mes notes de la réunion']
chat_fr = ['bonjour !', 'merci pour ton aide', 'quelle est la capitale du Japon ?', 'comment dit-on « merci » en coréen ?',
           'écris un petit poème sur la mer', 'explique la gravité simplement', 'combien font 14 fois 6 ?',
           'des idées pour un dîner rapide ?', 'rends ce message plus poli : « Réponds-moi vite. »', 'bonne nuit tout le monde']

# questions answered from (or missing from) the chat itself: they carry recent messages
PLAN = [('Aki', 'Picnic is on Saturday at 11, bring drinks'), ('Ben', 'I will bring the blanket'),
        ('Chloé', 'Should we invite the neighbours?')]
chat_conv = [('when is the picnic?', PLAN), ('who brings the blanket?', PLAN), ('what time do we meet?', PLAN),
             ('what should I bring?', PLAN), ('did we decide about the neighbours?', PLAN),
             ('summarise what we said', PLAN), ('ピクニックは何時？', PLAN), ('qui apporte la couverture ?', PLAN)]

# Round 2 (2026-12-02): the first fine-tune missed three kinds; more varied examples of each (none from the tests).
CHATS = {
    'meeting': [('Rin', 'Review moved to Thursday 15:00, room B'), ('Tom', 'I will present the budget part'),
                ('Lea', 'Slides due Wednesday night')],
    'dinner': [('Mia', 'Dinner at Sushi Kanda, Friday 19:30'), ('Joe', 'I booked for 6'), ('Mia', 'Dress code is casual')],
    'trip': [('Ken', 'Flight leaves Narita at 08:10 on the 12th'), ('Sara', 'Hotel check-in after 15:00'),
             ('Ken', 'I will rent the car')],
    'project': [('Yui', 'Beta ships on the 20th'), ('Max', 'Marketing starts a week later'), ('Yui', 'Max owns the FAQ')],
    'game': [('Leo', 'Match on Sunday at 10, field 3'), ('Ava', 'Bring water and the orange shirts')],
}
CONV_Q = {
    'meeting': ['when is the review now?', 'which room again?', 'who presents the budget?', 'when are slides due?',
                'レビューはいつに変わった？', 'la revue est à quelle heure ?'],
    'dinner': ['where are we eating?', 'how many people did Joe book for?', 'is there a dress code?', 'what time is dinner?',
               '夕食は何時から？', 'on mange où vendredi ?'],
    'trip': ['what time is our flight?', 'who is renting the car?', 'when can we check in?', 'which airport do we leave from?',
             '飛行機は何時？', 'qui loue la voiture ?'],
    'project': ['when does the beta ship?', 'who owns the FAQ?', 'when does marketing start?', 'what did Yui say about the FAQ?',
                'ベータはいつ出る？', 'le marketing commence quand ?'],
    'game': ['where is the match?', 'what should we bring?', 'which shirts do we wear?', 'is the match on Saturday?',
             '試合はどこ？', 'on doit apporter quoi ?'],
}
# asked about the group's plans but not in the messages: still chat (the answer is "not mentioned yet")
CONV_MISSING = [('meeting', 'is there coffee at the review?'), ('dinner', 'who is paying?'), ('trip', 'how long is the flight?'),
                ('project', 'what is the beta called?'), ('game', 'who is the referee?'), ('dinner', '誰が払うの？'),
                ('trip', 'le vol dure combien de temps ?')]
CURRENT = ['how much is a bus ticket in Kyoto these days?', 'who won the election in France?', 'what was the score last night?',
           'is the Yamanote line running normally right now?', 'how much are eggs at the moment?', 'what is the latest iPhone?',
           'are the cherry blossoms out yet in Tokyo?', 'how busy is Narita this week?', 'what is on TV tonight?',
           'is the ramen place on 3rd street still open?', 'how long is the queue at the passport office these days?',
           'did it rain in Sapporo yesterday?', 'who is top of the J-League now?', 'what is the price of gold today?',
           'is there a typhoon coming this weekend?', '最近の新幹線の料金はいくら？', '昨日の夜の試合、どっちが勝った？',
           'en ce moment, combien coûte un ticket de métro à Paris ?', "qui a gagné le match d'hier soir ?"]
EVERYDAY = ['what should I name my new goldfish?', 'any name ideas for a black kitten?', 'what can I cook with potatoes and cheese?',
            'what goes well with salmon?', 'how long do I boil an egg for a soft yolk?', 'a good name for a band?',
            'what is a quick lunch with tofu?', 'suggest a dessert with apples', 'how do I keep basil fresh?',
            'what should I call my sourdough starter?', 'what is a nice name for a girl born in spring?',
            'how do I make miso soup?', 'what spices go in a curry?', 'is it ok to freeze bread?',
            '子猫の名前のアイデアある？', '卵とご飯で何が作れる？', "un nom pour un chiot ?", 'que faire avec des courgettes ?']

# Round 3 (2026-12-02): everyday maths and conversions are chat; saving to a named file is tools; wider general chat.
MATHS = ['how many seconds in 2 hours?', 'what is 15% of 80?', 'how many grams in 2.5 kilos?', 'half of 3/4 cup is how much?',
         'how many weeks are 90 days?', 'what is 7 squared?', 'convert 5 miles to km', 'how many cm is 6 feet?',
         'if I save 3000 yen a week, how much in a year?', 'what is 1/8 as a percentage?', 'round 3.14159 to two decimals',
         'how many minutes are 2.25 hours?', '100ドルは何ユーロくらい？ だいたいで', '2時間半は何分？', 'combien de minutes dans 4 heures ?']
NAMED_FILE = ['save this list as shopping.md', 'write the plan into plan.txt', 'put these addresses in contacts.csv',
              'keep the agenda in agenda.md', 'export our todos to todos.txt', 'store the summary in notes/summary.md',
              'メモを memo.txt に保存して', 'enregistre la liste dans courses.txt']
GENERAL = ['what does "serendipity" mean?', 'is it "affect" or "effect" here: the rain will ___ the game?',
           'what is an idiom for being very happy?', 'why do cats purr?', 'how far is the sun?', 'who painted the Mona Lisa?',
           'what is the plural of "cactus"?', 'write a two-line birthday wish for a coworker', 'suggest a title for my essay on trees',
           'what is the difference between "who" and "whom"?', 'how do volcanoes form?', 'what language is spoken in Brazil?',
           'give me a fun fact about octopuses', 'correct this: "Me and him goes to school."', 'what is a synonym for "big"?',
           'summarise the plot of Romeo and Juliet', 'what year did World War II end?', 'is a whale a fish?',
           'how do I politely decline an invitation?', 'what rhymes with "light"?', '「いただきます」の意味は？', '富士山の高さは？',
           "quelle est la différence entre « savoir » et « connaître » ?", 'pourquoi le ciel est bleu ?']

def rows():
    for t in MATHS + GENERAL:
        yield t, [], 'chat'
    for t in NAMED_FILE:
        yield t, [], 'tools'
    for name, qs in CONV_Q.items():
        for q in qs:
            yield q, CHATS[name], 'chat'
    for name, q in CONV_MISSING:
        yield q, CHATS[name], 'chat'
    for t in CURRENT:
        yield t, [], 'tools'
    for t in EVERYDAY:
        yield t, [], 'chat'
    yield from rows_round1()


def rows_round1():
    for t in tools_en + tools_ja + tools_fr:
        yield t, [], 'tools'
    for t in chat_en + chat_ja + chat_fr:
        yield t, [], 'chat'
    for t, h in chat_conv:
        yield t, h, 'chat'


if __name__ == '__main__':
    sys.path.insert(0, '.')
    from routing import ROUTING
    from routing_holdout import HOLDOUT
    tests = {c['text'].removeprefix('@mini ').strip().lower() for c in ROUTING + HOLDOUT}
    out, n = open(sys.argv[1], 'w'), {'tools': 0, 'chat': 0}
    question = {'route': {'type': 'choice', 'instructions': 'Who should handle the new chat message, `message`? '
                          '`recent` holds the chat\'s latest messages.', 'criteria': {
        'chat': 'answerable from general knowledge or from the recent messages',
        'tools': 'needs something outside this conversation: files, the web, current facts, making things, changes'}}}
    for text, hist, want in rows():
        assert text.lower() not in tests, f'a test request leaked into training: {text}'
        recent = ' | '.join(f'{a}: {m}' for a, m in hist) or '(none)'
        out.write(json.dumps({'state': {'message': text, 'recent': recent}, 'questions': question,
                              'expected': {'route': want}}, ensure_ascii=False) + '\n')
        n[want] += 1
    print(n)
