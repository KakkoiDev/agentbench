"""Correct answers for genui-v1's ten requests, written by hand, one per format (2026-12-08). Two uses:

  selftest   every gold answer must pass its format's checker and score 1.0 before a model run starts; a grader that
             under-reads a correct UI (on 2026-12-08 it skipped strings in lists and data a script renders) stops the run
             instead of skewing it
  --dry-run  the fake model answers with these, so the whole bench runs end to end in seconds without a GPU

The A2UI JSON answers are the Express ones compiled by A2UI's own SDK (check.mjs compile), so they are correct by
construction. The answers deliberately put data where models do (lists, a table's columns, a script's data) so the
grader is tested on those too.
"""

EXPRESS = {
    'contact': '''<a2ui>
surface("main")
$/f = {name: "", email: "", message: ""}
root = Card(col)
col = Column([title, nameF, emailF, msgF, send])
title = Text("Contact us")
nameF = TextField("Name", $/f/name)
emailF = TextField("Email", $/f/email)
msgF = TextField("Message", $/f/message, _, "longText")
send = Button(Text("Send"), "primary", Event("send", {name: $/f/name, email: $/f/email, message: $/f/message}))
</a2ui>''',
    'login': '''<a2ui>
surface("main")
$/f = {email: "", password: "", remember: false}
root = Card(col)
col = Column([emailF, pwF, rem, go])
emailF = TextField("Email", $/f/email)
pwF = TextField("Password", $/f/password, _, "obscured")
rem = CheckBox("Remember me", $/f/remember)
go = Button(Text("Sign in"), "primary", Event("sign_in", {email: $/f/email, remember: $/f/remember}))
</a2ui>''',
    'weather': '''<a2ui>
surface("main")
root = Card(col)
col = Column([city, now, days])
city = Text("Lyon")
now = Text("14°C, light rain")
days = Row([tue, wed, thu])
tue = Text("Tue 12°C")
wed = Text("Wed 15°C")
thu = Text("Thu 17°C")
</a2ui>''',
    'todo': '''<a2ui>
surface("main")
$/t = {a: true, b: false, c: false, d: false, new: ""}
root = Column([a, b, c, d, newF, add])
a = CheckBox("Buy milk", $/t/a)
b = CheckBox("Call the bank", $/t/b)
c = CheckBox("Book dentist", $/t/c)
d = CheckBox("Renew passport", $/t/d)
newF = TextField("New task", $/t/new)
add = Button(Text("Add task"), _, Event("add_task", {title: $/t/new}))
</a2ui>''',
    'booking': '''<a2ui>
surface("main")
$/b = {date: "", time: "", size: ["2"]}
root = Card(col)
col = Column([dateF, timeF, sizeF, book])
dateF = DateTimeInput($/b/date, true, false, _, _, "Date")
timeF = DateTimeInput($/b/time, false, true, _, _, "Time")
sizeF = ChoicePicker("Party size (people)", "mutuallyExclusive", [{label: "1", value: "1"}, {label: "2", value: "2"}, {label: "3", value: "3"}, {label: "4", value: "4"}, {label: "5", value: "5"}, {label: "6", value: "6"}, {label: "7", value: "7"}, {label: "8", value: "8"}], $/b/size)
book = Button(Text("Book table"), "primary", Event("book", {date: $/b/date, time: $/b/time, size: $/b/size}))
</a2ui>''',
    'product': '''<a2ui>
surface("main")
$/p = {size: []}
root = Card(col)
col = Column([img, name, price, sizeF, add])
img = Image("https://example.com/trail-runner-2.jpg", "Trail Runner 2")
name = Text("Trail Runner 2")
price = Text("¥12,800")
sizeF = ChoicePicker("Size", "mutuallyExclusive", [{label: "24", value: "24"}, {label: "25", value: "25"}, {label: "26", value: "26"}, {label: "27", value: "27"}, {label: "28", value: "28"}], $/p/size)
add = Button(Text("Add to cart"), "primary", Event("add_to_cart", {size: $/p/size}))
</a2ui>''',
    'settings': '''<a2ui>
surface("main")
$/s = {name: "", email: true, push: false, public: false}
root = Tabs([{title: "Profile", child: profile}, {title: "Notifications", child: notif}, {title: "Privacy", child: privacy}])
profile = Column([nameF, save])
nameF = TextField("Display name", $/s/name)
save = Button(Text("Save"), "primary", Event("save", {name: $/s/name}))
notif = Column([em, pu])
em = CheckBox("Email", $/s/email)
pu = CheckBox("Push", $/s/push)
privacy = Column([pub])
pub = CheckBox("Show my profile publicly", $/s/public)
</a2ui>''',
    'expenses': '''<a2ui>
surface("main")
root = Card(col)
col = Column([title, r1, r2, r3, r4, r5, total, export])
title = Text("November expenses")
r1 = Text("Rent ¥85,000")
r2 = Text("Groceries ¥23,450")
r3 = Text("Transport ¥9,800")
r4 = Text("Phone ¥3,300")
r5 = Text("Gym ¥7,000")
total = Text("Total ¥128,550")
export = Button(Text("Export CSV"), _, Event("export_csv"))
</a2ui>''',
    'flights': '''<a2ui>
surface("main")
root = Column([title, f1, f2, f3])
title = Text("Tokyo to Osaka")
f1 = Row([Text("ANA 08:00-09:10 ¥14,200"), Button(Text("Select"), _, Event("select", {flight: "ANA"}))])
f2 = Row([Text("JAL 09:30-10:40 ¥13,900"), Button(Text("Select"), _, Event("select", {flight: "JAL"}))])
f3 = Row([Text("Peach 11:15-12:30 ¥6,480"), Button(Text("Select"), _, Event("select", {flight: "Peach"}))])
</a2ui>''',
    'survey': '''<a2ui>
surface("main")
$/s = {rating: 5, liked: [], comment: ""}
root = Card(col)
col = Column([rate, liked, comment, submit])
rate = Slider("Rating", 1, 10, $/s/rating)
liked = ChoicePicker("What did you like?", "multipleSelection", [{label: "Speed", value: "speed"}, {label: "Price", value: "price"}, {label: "Support", value: "support"}], $/s/liked)
comment = TextField("Comment", $/s/comment, _, "longText")
submit = Button(Text("Submit"), "primary", Event("submit", {rating: $/s/rating, liked: $/s/liked, comment: $/s/comment}))
</a2ui>''',
}

OPENUI = {
    'contact': '''root = Stack([form])
form = Form("contact", btns, [f1, f2, f3])
f1 = FormControl("Name", Input("name", "Your name"))
f2 = FormControl("Email", Input("email", "you@example.com", "email"))
f3 = FormControl("Message", TextArea("message", "Your message"))
btns = Buttons([Button("Send", @ToAssistant("Send the contact form"))])''',
    'login': '''root = Stack([form])
form = Form("login", btns, [f1, f2, f3])
f1 = FormControl("Email", Input("email", "Email", "email"))
f2 = FormControl("Password", Input("password", "Password", "password"))
f3 = FormControl("Options", CheckBoxGroup("opts", [CheckBoxItem("Remember me", "Stay signed in", "remember")]))
btns = Buttons([Button("Sign in", @ToAssistant("Sign in"))])''',
    'weather': '''root = Card([head, now, forecast])
head = CardHeader("Lyon", "Weather")
now = TextContent("14°C, light rain")
forecast = Table([Col("Day", ["Tue", "Wed", "Thu"]), Col("°C", [12, 15, 17], "number")])''',
    'todo': '''root = Stack([todos, form])
todos = CheckBoxGroup("todo", [CheckBoxItem("Buy milk", "Done", "milk", true), CheckBoxItem("Call the bank", "", "bank"), CheckBoxItem("Book dentist", "", "dentist"), CheckBoxItem("Renew passport", "", "passport")])
form = Form("add", Buttons([Button("Add task", @ToAssistant("Add the new task"))]), [FormControl("New task", Input("task", "New task"))])''',
    'booking': '''root = Stack([form])
form = Form("booking", btns, [d, t, p])
d = FormControl("Date", DatePicker("date"))
t = FormControl("Time", Input("time", "19:00"))
p = FormControl("Party size", Select("people", [SelectItem("1", "1"), SelectItem("2", "2"), SelectItem("3", "3"), SelectItem("4", "4"), SelectItem("5", "5"), SelectItem("6", "6"), SelectItem("7", "7"), SelectItem("8", "8")], "People"))
btns = Buttons([Button("Book table", @ToAssistant("Book the table"))])''',
    'product': '''root = Card([img, head, form])
img = ImageBlock("https://example.com/trail-runner-2.jpg", "Trail Runner 2")
head = CardHeader("Trail Runner 2", "¥12,800")
form = Form("buy", Buttons([Button("Add to cart", @ToAssistant("Add to cart"))]), [FormControl("Size", Select("size", [SelectItem("24", "24"), SelectItem("25", "25"), SelectItem("26", "26"), SelectItem("27", "27"), SelectItem("28", "28")]))])''',
    'settings': '''root = Stack([tabs])
tabs = Tabs([TabItem("profile", "Profile", [profile]), TabItem("notifications", "Notifications", [notif]), TabItem("privacy", "Privacy", [privacy])])
profile = Form("profile", Buttons([Button("Save", @ToAssistant("Save the profile"))]), [FormControl("Display name", Input("display_name", "Display name"))])
notif = SwitchGroup("notify", [SwitchItem("Email", "", "email", true), SwitchItem("Push", "", "push")])
privacy = SwitchGroup("privacy", [SwitchItem("Show my profile publicly", "", "public")])''',
    'expenses': '''root = Stack([head, table, btns])
head = CardHeader("November expenses")
table = Table([Col("Item", ["Rent", "Groceries", "Transport", "Phone", "Gym", "Total"]), Col("Amount (¥)", [85000, 23450, 9800, 3300, 7000, 128550], "number")])
btns = Buttons([Button("Export CSV", @ToAssistant("Export CSV"))])''',
    'flights': '''root = Stack([head, list])
head = CardHeader("Tokyo to Osaka")
list = ListBlock([ListItem("ANA 08:00-09:10", "¥14,200", null, "Select", @ToAssistant("Select ANA")), ListItem("JAL 09:30-10:40", "¥13,900", null, "Select", @ToAssistant("Select JAL")), ListItem("Peach 11:15-12:30", "¥6,480", null, "Select", @ToAssistant("Select Peach"))])''',
    'survey': '''root = Stack([form])
form = Form("survey", btns, [r, l, c])
r = FormControl("Rating", Slider("rating", "discrete", 1, 10, 1))
l = FormControl("What did you like?", CheckBoxGroup("liked", [CheckBoxItem("Speed", "", "speed"), CheckBoxItem("Price", "", "price"), CheckBoxItem("Support", "", "support")]))
c = FormControl("Comment", TextArea("comment", "Comment"))
btns = Buttons([Button("Submit", @ToAssistant("Submit the survey"))])''',
}

HTML = {
    'contact': '''<form onsubmit="event.preventDefault()"><label>Name <input name="name"></label><label>Email <input type="email" name="email"></label>
<label>Message <textarea name="message"></textarea></label><button>Send</button></form>''',
    'login': '''<form onsubmit="event.preventDefault()"><label>Email <input type="email"></label><label>Password <input type="password"></label>
<label><input type="checkbox"> Remember me</label><button>Sign in</button></form>''',
    'weather': '''<section><h2>Lyon</h2><p>14°C, light rain</p><ul id="days"></ul>
<script>for (const [d, t] of [["Tue", 12], ["Wed", 15], ["Thu", 17]]) document.getElementById("days").insertAdjacentHTML("beforeend", `<li>${d} ${t}°C</li>`);</script></section>''',
    'todo': '''<ul><li><label><input type="checkbox" checked> Buy milk</label></li><li><label><input type="checkbox"> Call the bank</label></li>
<li><label><input type="checkbox"> Book dentist</label></li><li><label><input type="checkbox"> Renew passport</label></li></ul>
<input id="t" placeholder="New task"><button onclick="add()">Add task</button><script>function add() {}</script>''',
    'booking': '''<form onsubmit="event.preventDefault()"><label>Date <input type="date"></label><label>Time <input type="time"></label>
<label>Party size <select><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>7</option><option>8</option></select> people</label>
<button>Book table</button></form>''',
    'product': '''<article><img src="https://example.com/trail-runner-2.jpg" alt="Trail Runner 2"><h2>Trail Runner 2</h2><p>¥12,800</p>
<select id="size"><option>24</option><option>25</option><option>26</option><option>27</option><option>28</option></select>
<button onclick="alert('added')">Add to cart</button></article>''',
    'settings': '''<div role="tablist"><button role="tab" onclick="show('p')">Profile</button><button role="tab" onclick="show('n')">Notifications</button><button role="tab" onclick="show('v')">Privacy</button></div>
<section id="p"><label>Display name <input></label><button onclick="save()">Save</button></section>
<section id="n" hidden><label><input type="checkbox" role="switch"> Email</label><label><input type="checkbox" role="switch"> Push</label></section>
<section id="v" hidden><label><input type="checkbox" role="switch"> Show my profile publicly</label></section>
<script>function show(id) { for (const s of document.querySelectorAll("section")) s.hidden = s.id !== id; } function save() {}</script>''',
    'expenses': '''<h2>November expenses</h2><table id="t"></table><button id="x">Export CSV</button>
<script>const rows = [["Rent", "¥85,000"], ["Groceries", "¥23,450"], ["Transport", "¥9,800"], ["Phone", "¥3,300"], ["Gym", "¥7,000"], ["Total", "¥128,550"]];
document.getElementById("t").innerHTML = rows.map(([a, b]) => `<tr><td>${a}</td><td>${b}</td></tr>`).join("");
document.getElementById("x").onclick = () => {};</script>''',
    'flights': '''<h2>Tokyo to Osaka</h2><ul><li>ANA 08:00-09:10 ¥14,200 <button onclick="pick('ANA')">Select</button></li>
<li>JAL 09:30-10:40 ¥13,900 <button onclick="pick('JAL')">Select</button></li><li>Peach 11:15-12:30 ¥6,480 <button onclick="pick('Peach')">Select</button></li></ul>
<script>function pick(f) {}</script>''',
    'survey': '''<form onsubmit="event.preventDefault()"><label>Rating <input type="range" min="1" max="10"></label>
<fieldset><legend>What did you like?</legend><label><input type="checkbox"> Speed</label><label><input type="checkbox"> Price</label><label><input type="checkbox"> Support</label></fieldset>
<label>Comment <textarea></textarea></label><button>Submit</button></form>''',
}

GOLD = {'a2ui-express': EXPRESS, 'openui': OPENUI, 'html': HTML}   # a2ui-json: EXPRESS compiled (genui_bench.gold)
