"""Held-out routing requests (2026-12-02), written BEFORE tuning the router to 100% on routing.py, and never used to
tune it: they say whether a change routes better in general or only memorised the 53 tuning cases. Same labels:
'tools' (files, the web, anything current, pictures, music, todos, flow board, Minimaton's code) or 'chat'."""

_HOLDOUT = [
    # tools: the person's own things, without the obvious words
    ('tools', 'en', 'what was the name of the plumber I noted down?'),
    ('tools', 'en', 'add milk and eggs to the shopping list'),
    ('tools', 'en', 'how many receipts did I keep from October?'),
    ('tools', 'en', 'summarise the meeting notes from Tuesday'),
    ('tools', 'en', 'merge the two guest lists into one'),
    ('tools', 'en', 'which of my recipes use pumpkin?'),
    ('tools', 'en', 'turn my running log into a weekly total'),
    ('tools', 'en', 'what is in the folder Mom shared?'),
    # tools: current or outside facts
    ('tools', 'en', 'is it going to rain in Osaka tomorrow?'),
    ('tools', 'en', "what's the yen to euro rate today?"),
    ('tools', 'en', 'when does the next Pokémon movie come out?'),
    ('tools', 'en', 'find me a cheap flight to Seoul next month'),
    # tools: making things, the chat's tools, Minimaton itself
    ('tools', 'en', 'can you sketch a little fox for the invitation?'),
    ('tools', 'en', 'something calm to play while the baby sleeps, about 20 minutes'),
    ('tools', 'en', 'remind everyone here to bring snacks, put it on our list'),
    ('tools', 'en', 'add a step for "book the venue" to our plan'),
    ('tools', 'en', 'the send button is too small on my phone, can you make it bigger?'),
    # tools: Japanese and French
    ('tools', 'ja', '先月の領収書を合計して'),
    ('tools', 'ja', '明日の東京の天気は？'),
    ('tools', 'ja', '旅行の写真を日付順に並べ替えて'),
    ('tools', 'ja', '会議のメモを要約して'),
    ('tools', 'ja', '猫のイラストを描いて'),
    ('tools', 'fr', 'combien ai-je dépensé en courses ce mois-ci ?'),
    ('tools', 'fr', 'quel temps fera-t-il à Paris demain ?'),
    ('tools', 'fr', "ajoute « appeler le dentiste » à nos tâches"),
    # chat: knowledge, writing, talk, sometimes with a misleading word
    ('chat', 'en', 'how do I say "thank you very much" in Korean?'),
    ('chat', 'en', 'write a short poem about autumn'),
    ('chat', 'en', 'what is the difference between a crocodile and an alligator?'),
    ('chat', 'en', 'can you explain compound interest simply?'),
    ('chat', 'en', 'give me three ideas for a rainy Sunday with kids'),
    ('chat', 'en', 'rewrite this to sound friendlier: "Send me the report now."'),
    ('chat', 'en', 'is a tomato a fruit or a vegetable?'),
    ('chat', 'en', 'how many days are there in a leap year?'),
    ('chat', 'en', 'what does "file a complaint" mean?'),
    ('chat', 'en', 'tell me a joke about cats'),
    ('chat', 'en', 'good morning! how are you?'),
    ('chat', 'en', 'thanks, that helped a lot'),
    ('chat', 'en', 'what should I cook with chicken and rice?'),
    ('chat', 'en', 'can you check my grammar: "She dont like apples."'),
    ('chat', 'ja', 'ありがとう！'),
    ('chat', 'ja', '「よろしくお願いします」を英語で言うと？'),
    ('chat', 'ja', '短い誕生日メッセージを書いて'),
    ('chat', 'ja', '地球から月までの距離は？'),
    ('chat', 'fr', 'merci beaucoup !'),
    ('chat', 'fr', "écris un petit mot d'anniversaire pour ma sœur"),
    ('chat', 'fr', 'quelle est la capitale du Canada ?'),
    ('chat', 'fr', 'explique-moi la photosynthèse simplement'),
    ('chat', 'fr', 'comment on dit « bon appétit » en japonais ?'),
]

HOLDOUT = [dict(id=f'holdout-{lang}-{i}', text='@mini ' + text, ambient=False, want=want, set='holdout')
           for i, (want, lang, text) in enumerate(_HOLDOUT)]
