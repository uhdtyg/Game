# Module contract (georges/) — read georges/data.py first
Python 3.10+, only dependency pygame (use API common to pygame 2 and pygame-ce). No image/audio files. All art sits on the 640x360 grid of pixel.py. Each owner edits only their own files.
Units: positions are design pixels on 1280x720. States: "raw", "cooked", "burnt".

## sim.py — pure logic, NO pygame import
```
Item: dataclass(kind:str, state:str="raw", toppings:list[str]=[])   # kind = ingredient id, or "pizza" (toppings includes the dough id)
   # ingredients with station None are always state "raw" and ready to use as is
CookSlot: item:Item|None, elapsed:float, cook_time:float, .progress -> elapsed/cook_time (0 if empty; >=1 cooked, >=BURN_FACTOR burnt)
Board: items:list[Item]
OrderItem: recipe:str, gf:bool, done:bool ; .components (list of ids), .label, .price
Customer: id, look:int(seed), order:list[OrderItem], patience:float, max_patience:float, state "waiting"|"happy"|"angry", leave_timer:float ; .mood -> patience/max_patience 0..1
Game(day=1, money=0, upgrades=None:dict[str,int], seed=None, difficulty="normal")
  .day .money .upgrades .time_left .phase ("open"|"closing"|"over") .customers:list[Customer|None] (len 4) .stations:dict[str,list[CookSlot]] (unlocked slots only) .boards:list[Board] (4)
  .hand: Item | Board-plate | None ; .hand_board: int|None (set when holding the plate from board i; hand is then None and the food stays on the board)
  .day_stats dict: served, lost, revenue, tips, supplies(cost), wrong ; .target ; .goal_met ; .earned = revenue + tips - supplies
  .events:list[tuple] appended, UI drains: ("sound",name) ("popup",text,x,y,good:bool) ("dish_ready"...) optional
  update(dt); 
  click_bin(ing); click_slot(station,i); click_board(i); click_customer(i); click_trash(); cancel()   # each returns bool = did something
  board_match(i)->(recipe_id,gf)|None
save_dict()/from_save + load/save helpers: load_progress(path)->dict, save_progress(path,dict) {day,money,upgrades,best_day,difficulty}; corrupt or missing -> fresh.
buy_upgrade(progress, id)->bool ; upgrade_cost(progress,id)->int|None
```
Sound names: pickup place sizzle ding burn serve cash angry error trash bell(new customer) day_start day_win day_lose click

## art_food.py
```
draw_item(surf, item, cx, cy, size)          # Item, any kind/state, fits in a size x size box centred on cx,cy
draw_ingredient(surf, ing_id, state, cx, cy, size)
draw_dish(surf, recipe_id, gf, cx, cy, size) # finished dish on a plate, used for order icons (~40px) and menus (~150px)
draw_board_items(surf, items, rect)          # partially assembled food on a plate, items = list[Item]
```
## art_scene.py
```
draw_background(surf, t, day_progress)  # t seconds, 0..1. whole room, window, sea, counter back; everything y HUD_H..COUNTER_Y, and kitchen backdrop below
draw_staff(surf, t, busy)               # staff in the room; after the background, before customers
draw_counter(surf)                      # drawn after customers
draw_customer(surf, look, cx, bottom, mood, state, t)   # state as in sim
draw_station(surf, name, slots, t, unlocked_n)     # slots = list of CookSlot; appliance and slot frames, steam/smoke; NOT the food or progress bars
draw_station_fg(surf, name, slots, t)              # over the food: basket wires, bubbles, oven door glass, smoke
draw_board(surf, i, highlight) ; draw_trash(surf, hover) ; draw_bin(surf, rect, hover, locked)
draw_title_exterior(surf, t)            # full 1280x720 street view for the title screen; leave the area x 400-880, y 330-690 calm for menu buttons
```
## sound.py
```
Sound(); .play(name) ; .set_muted(bool) ; .muted ; .start_music() ; .stop_music()   # never raises, even with no audio device
```

# Multiplayer (same Wi-Fi)
One computer runs `python host.py` (standard library only, Python 3.9+). It owns the rules (`team.py`) and serves the browser page;
every player, the host included, plays in a browser, which draws snapshots and sends clicks.

## team.py — pure logic, built on sim.py; no pygame, no networking
Money modes: "shared" (one bank, team goal), "mixed" (team goal, own wallets, leaderboard), "versus" (own wallets, no goal, highest profit wins the day).
```
class Kitchen(sim.Game):     # one multiplayer day
  Kitchen(day, crew, mode, difficulty="normal", upgrades=None, seed=None)
    crew: {section_id: worker_id}         # open sections only; worker_id = player id, or "bot:<section>" for a bot
  .workers: {worker_id: Worker}           # Worker: sections(set), hand, hand_board, boards(4), unlocked(set of ingredients), stats(same keys as day_stats), .earned
  act(worker_id, cmd, *args) -> bool      # cmd: "bin" ing | "slot" station i | "board" i | "customer" i | "trash" | "cancel". Never raises on bad input.
  update(dt)                              # also runs the bots
  set_bot(worker_id, True|False)          # a disconnected player's sections are run by a stand-in bot until they return; free of charge
  .events: list of (worker_id or None, event)   # None = everyone; event tuples as in sim.py; popups about a customer/slot go to the worker concerned
  snapshot(worker_id) -> dict             # JSON-safe, everything that worker's screen needs (format below)
Only dishes of open sections (D.section_recipes) are ordered. A worker may only use bins, stations and dishes of their sections.
CookSlot gets .owner (worker_id): only the owner may take cooked food out; anybody allowed on the station may clear burnt food.
Customers order up to 3 dishes when 4+ sections are open. Customer pays each dish to the worker who serves it.
class Match:                 # the week: wallets, bots, upgrades; between and during days
  Match(mode, difficulty="normal", start_money=150)
  .day .bank(shared) .wallets{pid: money} .upgrades .claims{section: pid} .bots{section: hirer pid} .week_profit{pid: total}
  add_player(pid, name) remove_player(pid) claim(pid, section)->bool (toggles own claim; not if someone else's or a bot's)
  hire(pid, section)->bool (toggle; charged D.. BOT_WAGE only when the day starts; refuses if the payer cannot afford all hired bots)
  buy(pid, upgrade)->bool    # shared: bank; else own wallet, and station upgrades only by a player holding a section with that station
  can_start()->(bool, reason) ; start_day()->Kitchen ; finish_day(kitchen)->results dict (JSON-safe, see below)
  lobby_snapshot()->dict     # JSON-safe: day, mode, difficulty, bank, wallets, claims, bots, upgrades, upgrade upgrade_costs, target
```
A bot's profit minus its wage goes to its hirer (mixed/versus) or the bank (shared). Leaderboards count it for the hirer.
results: {day, mode, target, earned, goal_met, next_day(bool), rows:[{pid,name,sections,served,revenue,tips,supplies,wages,profit,week}] best first, winner: pid|None, bank}
In shared/mixed the day repeats when the goal is missed (takings kept); versus always moves on.
snapshot: {day,time_left,length,phase,target,earned,mode,mine:{sections,unlocked,earned,money,hand,hand_board,boards},
 customers:[null|{id,look,patience,max_patience,state,leave_timer,order:[{recipe,gf,done,section}]}], stations:{name:[{item,elapsed,cook_time,owner}]},
 workers:[{id,sections,bot,earned}]}   item = null | {kind,state,toppings}

## Around it
`room.py` Room: players, lobby, running day, results; connection-agnostic, sockets need send(dict), close(), backed_up.
`hostlib.py` serves it over Wi-Fi; `web/web_main.py` HostLink runs it in the hosting browser. `net.py` RemoteGame is the client side,
`multi.py` its screens. `ui.is_touch()` switches to finger-sized layouts.
