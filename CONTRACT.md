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
