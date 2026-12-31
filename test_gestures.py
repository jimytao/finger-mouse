"""用模拟的三维手来检查手势逻辑。运行：.venv\\Scripts\\python.exe test_gestures.py"""
import unittest

import numpy as np

import gestures as g
from sim import back, call, fist, hold, path, pinched, point, pose, thumb_side, thumb_up, two, views

O = pose()
BEGIN = hold(1)


moves = []        # 上一次 play() 里鼠标的移动
sideways = []     # 上一次 play() 里每次滚动的左右分量


def play(frames, distance=.6, left=False, seed=0, flip_label=False):
    """返回 (除滚动外的事件名, 上下滚动总量)。左右分量记在 sideways 里。"""
    tracker, names, total = g.Tracker(), [], 0.0
    moves.clear()
    sideways.clear()
    for i, (t, pts, world) in enumerate(views(frames, distance, left, seed=seed)):
        side = "Left" if left != (flip_label and i % 3 == 0) else "Right"
        for _, _, events in tracker.update(t, [(side, 0.9, pts, world)]):
            for name, value in events:
                if name == g.SCROLL:
                    total += value[1]
                    sideways.append(value[0])
                elif name == g.MOVE:
                    moves.append(value)
                elif name not in (g.HOLD, g.PAN, g.DRAG_START, g.DRAG_END):
                    names.append(name)
    return names, total


def raw_events(frames, distance=.6, left=False, seed=0):
    """所有事件，原样返回。"""
    tracker, out = g.Tracker(), []
    for t, pts, world in views(frames, distance, left, seed=seed):
        for _, _, events in tracker.update(t, [("Left" if left else "Right", 0.9, pts, world)]):
            out += events
    return out


def play_both(right, left, distance=.7, seed=0, drop=()):
    """两只手一起。drop: 哪些帧左手没被看到。返回 (事件名, 滚动量, 缩放量)。"""
    tracker, names, total, zoom = g.Tracker(), [], 0.0, 0.0
    pair = zip(views(right, distance, False, seed=seed), views(left, distance, True, seed=seed + 9))
    for i, ((t, p, w), (_, p2, w2)) in enumerate(pair):
        dets = [("Right", .9, p, w)] + ([] if i in drop else [("Left", .9, p2, w2)])
        for *_, events in tracker.update(t, dets if i % 2 else dets[::-1]):
            for name, value in events:
                total += abs(value[0]) + abs(value[1]) if name == g.SCROLL else 0
                zoom += value if name == g.ZOOM else 0
                if name not in (g.SCROLL, g.ZOOM, g.HOLD, g.MOVE, g.PAN, g.DRAG_START, g.DRAG_END):
                    names.append(name)
    return names, total, zoom


def mirrored(x0, *steps):
    """两只手对称地动：steps 里是 (秒, 姿势函数, 离中间多远, 其他参数)。"""
    out = []
    for sign in (1, -1):
        o = pose(x=sign * x0)
        out.append(hold(1, o) + path(o, *[(sec, f(x=sign * x, **kw)) for sec, f, x, kw in steps]))
    return out


class Gestures(unittest.TestCase):
    def each(self, frames, **kw):
        return [play(frames, d, left, seed, **kw)
                for left in (False, True) for d in (0.4, 0.7, 1.2) for seed in range(2)]

    def check(self, frames, *expected, **kw):
        for names, total in self.each(frames, **kw):
            self.assertEqual(names, list(expected))
            self.assertEqual(total, 0)
            self.assertEqual(sum(map(abs, sideways)), 0)

    def drag(self, dx, dy, *then):
        """捏住，往 (dx, dy) 拖（米），停住，松开。then: 松开前再拖到哪些位置。"""
        p, q = pinched(.1), pinched(.1, x=dx, y=dy)
        steps = [(.2, p), (.2, p), (.6, q), (.2, q)]
        for x, y in then:
            steps += [(.6, pinched(.1, x=x, y=y)), (.2, pinched(.1, x=x, y=y))]
        return BEGIN + path(O, *steps, (.2, pose(x=steps[-1][1][8], y=steps[-1][1][9])))

    def test_open_palm_starts(self):
        self.check(hold(3), g.START)

    def test_nothing_before_start(self):
        a, b = two(x=-.08), two(x=.08)
        self.check(path(a, (.5, a), (.2, b), (.5, b)))
        self.check(path(pinched(), (.5, pinched()), (.4, pinched(y=-.1)), (.3, pinched(y=-.1))))

    def test_fist_stops_until_open_again(self):
        self.check(BEGIN + path(O, (.2, fist()), (.6, fist()), (.3, two(x=-.08)), (.3, two(x=-.08)),
                                (.2, two(x=.08)), (.5, two(x=.08)), (.3, O), (.9, O)),
                   g.START, g.STOP, g.START)

    def test_slow_fist_also_stops(self):
        self.check(BEGIN + path(O, (1.2, fist()), (.5, fist())), g.START, g.STOP)

    def test_pinch_drag_scrolls_with_hand(self):
        for dy in (-.1, .1):
            for rest in (0, .35, .7):
                p, q = pinched(rest), pinched(rest, y=dy)
                for names, total in self.each(BEGIN + path(O, (.25, p), (.2, p), (.6, q), (.3, q), (.2, pose(y=dy)))):
                    self.assertEqual(names, [g.START])
                    self.assertGreater(total * (1 if dy > 0 else -1), 0.6)

    def test_sideways_drag_scrolls_sideways(self):
        for dx in (-.1, .1):
            for names, total in self.each(self.drag(dx, 0)):
                self.assertEqual((names, total), ([g.START], 0))
                self.assertGreater(sum(sideways) * (1 if dx > 0 else -1), .6)

    def test_nearly_straight_drag_stays_on_its_axis(self):
        """手往下拖时歪了一点，页面只上下走，不会斜着走。"""
        for names, total in self.each(self.drag(.035, .1)):
            self.assertGreater(total, .6)
            self.assertEqual(sum(map(abs, sideways)), 0)
        for names, total in self.each(self.drag(.1, -.035)):
            self.assertEqual(total, 0)
            self.assertGreater(sum(sideways), .6)

    def test_slanted_drag_moves_freely(self):
        """一开始就明显斜着拖，像看地图，两个方向都跟着走。"""
        for names, total in self.each(self.drag(.08, .08)):
            self.assertGreater(total, .4)
            self.assertGreater(sum(sideways), .4)

    def test_clear_turn_sideways_unlocks(self):
        """先往下滚，然后手停住、明显往右拖，就不再锁着上下。"""
        for names, total in self.each(self.drag(0, .08, (.1, .08))):
            self.assertGreater(total, .4)
            self.assertGreater(sum(sideways), .4)

    def test_long_scroll_with_slow_drift_stays_locked(self):
        """一路往下滚很长，手慢慢往旁边偏，也一直只上下走。"""
        for names, total in self.each(self.drag(.01, .06, (.025, .14), (.04, .22))):
            self.assertGreater(total, 1.5)
            self.assertEqual(sum(map(abs, sideways)), 0)

    def test_drag_reports_start_free_moves_and_end(self):
        """地图里要用不锁方向的 PAN：方向锁住时它照样带着横向移动；开始和松开各报一次。"""
        for left in (False, True):
            events = raw_events(self.drag(.035, .1), left=left)
            names = [n for n, _ in events]
            self.assertEqual((names.count(g.DRAG_START), names.count(g.DRAG_END)), (1, 1))
            self.assertLess(names.index(g.DRAG_START), names.index(g.PAN))
            self.assertGreater(names.index(g.DRAG_END), len(names) - 1 - names[::-1].index(g.PAN))
            self.assertEqual(sum(abs(v[0]) for n, v in events if n == g.SCROLL), 0)
            self.assertGreater(sum(v[0] for n, v in events if n == g.PAN), .2)

    def thumbs(self, *steps):
        """依次做大拇指手势，每次之间张开手掌。steps: (方向, 停多久, 其他参数)。"""
        for left in (False, True):
            for d in (.4, .7, 1.2):
                seq = []
                for way, sec, kw in steps:
                    p = thumb_side(way, left, **kw)
                    seq += [(.3, p), (sec, p), (.3, O), (.3, O)]
                yield play(BEGIN + path(O, *seq), d, left)[0]

    def test_thumb_sideways_turns_page(self):
        for names in self.thumbs((-1, .9, {}), (1, .9, {}), (-1, .9, {})):
            self.assertEqual(names, [g.START, g.PAGE_PREV, g.PAGE_NEXT, g.PAGE_PREV])

    def test_thumb_sideways_counts_when_tilted(self):
        for roll in (-25, 25):
            for names in self.thumbs((-1, .9, {"roll": roll}), (1, .9, {"roll": roll})):
                self.assertEqual(names, [g.START, g.PAGE_PREV, g.PAGE_NEXT])

    def test_thumb_sideways_needs_a_hold_and_fires_once(self):
        for names in self.thumbs((-1, .1, {})):
            self.assertEqual(names, [g.START])
        for names in self.thumbs((-1, 4, {})):
            self.assertEqual(names, [g.START, g.PAGE_PREV])

    def test_fist_after_thumb_still_stops(self):
        p = thumb_side(-1)
        names, _ = play(BEGIN + path(O, (.3, p), (.9, p), (.2, fist()), (.7, fist())))
        self.assertEqual(names, [g.START, g.PAGE_PREV, g.STOP])

    def test_fist_seen_from_the_back_stops(self):
        """真实录制里出现过：手背朝镜头握拳，四指算出来的伸直程度有 0.3，一直认不出来，要转回手心才停。"""
        turned = pose(yaw=180)
        for curl in (.5, .55, .6):
            self.check(BEGIN + path(O, (.4, turned), (.3, turned), (.3, back(curl)), (.8, back(curl))), g.START, g.STOP)

    def test_loose_fingers_from_the_back_still_point_the_thumb(self):
        turned, p = pose(yaw=180), back(thumb=1)
        for names, _ in self.each(BEGIN + path(O, (.4, turned), (.3, turned), (.3, p), (.9, p), (.2, back()), (.8, back()))):
            self.assertIn(names, ([g.START, g.PAGE_PREV, g.STOP], [g.START, g.PAGE_NEXT, g.STOP]))

    def test_pinch_from_the_back_still_scrolls(self):
        a, b = pinched(.1, yaw=180), pinched(.1, yaw=180, y=.12)
        for names, total in self.each(BEGIN + path(O, (.4, pose(yaw=180)), (.3, a), (.3, a), (.6, b), (.3, b))):
            self.assertEqual(names, [g.START])
            self.assertGreater(total, .5)

    def test_swiping_an_open_palm_does_nothing(self):
        for x in (-.15, .15):
            self.check(BEGIN + path(O, (1.6, O), (.2, pose(x=x)), (.4, pose(x=x)), (.2, O), (.4, O)), g.START)

    def test_return_after_release_does_not_scroll(self):
        p, q = pinched(), pinched(y=.1)
        once = path(O, (.2, p), (.1, p), (.4, q), (.15, q), (.15, pose(y=.1)), (.4, O), (.1, O))
        for names, total in self.each(BEGIN + once * 3):
            self.assertGreater(total, 1.8)
            self.assertNotIn(g.STOP, names)

    def test_page_stops_when_fingers_part_a_little(self):
        """松手时两指只分开一点，手继续移动，页面不能再跟着滑。"""
        up, part = pinched(.1, y=-.08), pinched(.1, y=-.08, pinch=.55)
        after = pinched(.1, y=.06, pinch=.55)
        for names, total in self.each(BEGIN + path(O, (.2, pinched(.1)), (.2, pinched(.1)), (.4, up), (.2, up),
                                                   (.1, part), (.3, after), (.3, after))):
            self.assertEqual(names, [g.START])
            self.assertLess(total, -.5)

    def test_fast_drag_keeps_up(self):
        for names, total in self.each(BEGIN + path(O, (.2, pinched(.1)), (.2, pinched(.1)), (.15, pinched(.1, y=-.14)),
                                                   (.2, pinched(.1, y=-.14)))):
            self.assertLess(total, -.9)

    def test_fist_after_swipe_is_not_desktop(self):
        a, b = two(x=-.07), two(x=.07)
        self.check(BEGIN + path(O, (.4, a), (.2, a), (.2, b), (.5, b), (.15, fist(x=.07)), (.5, fist(x=.07))),
                   g.START, g.NEXT_WINDOW, g.STOP)

    def test_curved_swipe_down(self):
        a, mid, b = two(), two(roll=-25, pitch=25), two(roll=-30, pitch=75, y=.08)
        arc = [a + (mid - a) * k / 3 for k in (1, 2, 3)] + [mid + (b - mid) * k / 3 for k in (1, 2, 3)]
        back = two(roll=-25, pitch=60, y=.04)         # 挥到底弹回来一点
        self.check(BEGIN + path(O, (.4, a), (.2, a)) + arc + path(b, (.15, back), (.5, back)), g.START, g.DESKTOP)

    def test_swipe_down_that_ends_looking_like_one_finger(self):
        """真实录制里出现过：坐得远时往下挥，两指最后朝着镜头，中指看起来收着，漏掉了，1 秒后还误点了一下。"""
        a = two()
        low = pose(index=.35, middle=.7, ring=.9, pinky=.9, y=.12)
        tuck = pose(index=.35, middle=.7, ring=.9, pinky=.9, y=.12, press=1)
        self.check(BEGIN + path(O, (.4, a), (.4, a), (.25, low), (.6, low), (.1, tuck), (.3, tuck)), g.START, g.DESKTOP)

    def test_relaxing_hand_after_two_fingers_is_not_desktop(self):
        """两指手势做完，手放松垂下来，不能算往下挥。"""
        low = pose(index=.4, middle=.5, ring=.6, pinky=.6, y=.1)
        for sec in (.3, .4, .6):
            self.check(BEGIN + path(O, (.3, two()), (.3, two()), (sec, low), (.8, low)), g.START)

    def test_fist_while_lowering_two_fingers_is_not_desktop(self):
        for sec in (.15, .25, .4):
            low = fist(y=.12)
            self.check(BEGIN + path(O, (.4, two()), (.4, two()), (sec, low), (.6, low)), g.START, g.STOP)

    def test_pointing_works_soon_after_swipe_down(self):
        a, b, p = two(), two(y=.1), point(y=.1)
        frames = BEGIN + path(O, (.4, a), (.3, a), (.2, b), (.3, b), (.2, p), (.6, p), (.4, point(y=.1, x=.05)), (.2, point(y=.1, x=.05)))
        for names, _ in self.each(frames):
            self.assertEqual(names, [g.START, g.DESKTOP])
            self.assertGreater(sum(m[0] for m in moves), .3)

    def test_closing_the_fist_does_not_throw_the_pointer(self):
        p = point()
        for sec in (.2, .3, .5):
            for names, _ in self.each(BEGIN + path(O, (.3, p), (.8, p), (sec, fist()), (.5, fist()))):
                self.assertEqual(names, [g.START, g.STOP])
                self.assertLess(sum(np.hypot(*m[:2]) for m in moves), .05)

    def test_still_pinch_does_nothing(self):
        self.check(BEGIN + path(O, (.2, pinched()), (1, pinched()), (.2, O), (.4, O)), g.START)

    def test_two_finger_swipes(self):
        for a, b, event in ((two(x=-.07), two(x=.07), g.NEXT_WINDOW), (two(x=.07), two(x=-.07), g.PREV_WINDOW),
                            (two(y=-.05), two(y=.08), g.DESKTOP), (two(), two(pitch=65), g.DESKTOP),
                            (two(roll=-25), two(roll=30), g.NEXT_WINDOW)):
            once = path(a, (.2, a), (.22, b), (.2, b), (.4, a), (.4, a))
            # 上下挥过一次要放下两指才能再挥，左右不用
            between = path(a, (.2, O), (.2, O), (.4, a)) if event == g.DESKTOP else []
            self.check(BEGIN + path(O, (.5, a)) + once + between + once, g.START, event, event)

    def test_swipe_up_does_nothing(self):
        low, high = two(y=.07), two(y=-.06)
        self.check(BEGIN + path(O, (.3, low), (.3, low), (.2, high), (.4, high)), g.START)

    def test_raising_hand_after_down_does_nothing(self):
        low, high = two(y=.07), two(y=-.06)
        self.check(BEGIN + path(O, (.3, two()), (.3, two()), (.2, low), (.4, low), (.25, high), (1.5, high),
                                (.25, low), (.5, low)), g.START, g.DESKTOP)

    def test_staying_at_the_side_keeps_switching(self):
        a, b = two(x=-.02), two(x=.05)
        self.check(BEGIN + path(O, (.4, a), (.2, a), (.15, b), (1.75, b), (.3, a), (1.2, a)), g.START, *[g.NEXT_WINDOW] * 3)

    def test_small_side_swipe_counts(self):
        a, b = two(x=.015), two(x=-.03)
        self.check(BEGIN + path(O, (.4, a), (.2, a), (.12, b), (.4, b)), g.START, g.PREV_WINDOW)

    def test_call_is_voice_not_fist(self):
        for p in (call(), call(pinky=.25, ring=1)):
            self.check(BEGIN + path(O, (.3, p), (1.2, p), (.3, O), (.3, O)), g.START, g.VOICE)

    def test_short_call_does_nothing(self):
        self.check(BEGIN + path(O, (.2, call()), (.2, call()), (.2, O), (.5, O)), g.START)

    def test_thumb_up_plays(self):
        for left in (False, True):
            p = thumb_up(left)
            for d in (.4, .7, 1.2):
                names, _ = play(BEGIN + path(O, (.4, p), (1, p), (.4, O), (.3, O)), d, left)
                self.assertEqual(names, [g.START, g.PLAY])

    def test_waving_open_hand_does_nothing(self):
        a, b = pose(x=-.08), pose(x=.08, y=.05)
        self.check(BEGIN + path(O, (.2, a), (.2, b), (.2, a), (.2, b), (.3, O)), g.START)

    def test_putting_hand_down_does_nothing(self):
        away = pose(index=.4, middle=.5, ring=.6, pinky=.6, y=.3, pitch=30)
        self.check(BEGIN + path(O, (.5, away)), g.START)
        self.check(BEGIN + path(O, (.3, two()), (.3, two()), (.4, away)), g.START)

    def test_relaxing_after_drag_does_not_scroll_back(self):
        """真实录制里出现过：松开一半，手半握着放低再抬起，页面倒着滚。"""
        p, up = pinched(.1), pinched(.1, y=-.12)
        loose = pose(index=.45, middle=.6, ring=.65, pinky=.65, pinch=.8, y=.08)
        half = pose(index=.25, middle=.15, ring=.1, pinky=.1, pinch=.55, y=-.12)
        for names, total in self.each(BEGIN + path(O, (.2, p), (.3, p), (.5, up), (.4, up), (.15, half), (.3, loose),
                                                   (.3, loose), (.4, pose(index=.3, middle=.5, ring=.5, pinky=.5, pinch=.8)))):
            self.assertEqual(names, [g.START])
            self.assertLess(total, -.8)

    def test_thumb_press_clicks(self):
        p, q = point(), point(press=1)
        tap = path(p, (.12, q), (.08, q), (.12, p), (.12, p))
        for n in (1, 2, 3):
            self.check(BEGIN + path(O, (.3, p), (.6, p)) + tap * n + hold(.6, p), g.START, *[g.CLICK] * n)

    def test_tucked_thumb_opens_then_presses(self):
        """真实习惯：大拇指平时收着，点击时先张开再按回去，之后一直收着。"""
        rest, out = point(press=1), point()
        tap = path(rest, (.2, out), (.1, out), (.12, rest), (.12, rest))
        for n in (1, 2):
            self.check(BEGIN + path(O, (.3, rest), (.8, rest)) + tap * n + hold(1, rest), g.START, *[g.CLICK] * n)

    def test_pointer_still_moves_after_click_with_thumb_tucked(self):
        rest, out = point(press=1), point()
        far = point(press=1, x=.07)
        clicked = BEGIN + path(O, (.3, rest), (.8, rest), (.2, out), (.1, out), (.12, rest), (.8, rest))
        play(clicked)
        before = sum(m[0] for m in moves)
        play(clicked + path(rest, (.5, far), (.3, far)))
        self.assertGreater(sum(m[0] for m in moves) - before, .5)

    def test_thumb_drifting_in_while_moving_is_not_a_click(self):
        self.check(BEGIN + path(O, (.3, point()), (.6, point()), (.45, point(press=1, x=.09, y=.05)), (.8, point(press=1, x=.09, y=.05))), g.START)

    def test_curling_the_pointing_finger_does_not_scroll(self):
        p = point(press=1)
        half = point(press=1, index=.55)
        names, total = play(BEGIN + path(O, (.3, p), (.5, p), (.2, half), (.3, half), (.5, point(press=1, index=.55, y=.06)), (.3, p)))
        self.assertEqual((names, total), ([g.START], 0))

    def test_slow_press_clicks_when_hand_is_still(self):
        """大拇指张开，慢慢收回到食指根，也算点击。"""
        rest, out, half = point(press=1), point(), point(press=.75)
        for sec in (.25, .4, .5):
            self.check(BEGIN + path(O, (.3, rest), (1, rest), (.4, out), (.4, out), (sec, half), (.6, half)), g.START, g.CLICK)

    def test_tucking_thumb_right_after_pointing_is_not_a_click(self):
        out, rest = point(), point(press=1)
        self.check(BEGIN + path(O, (.3, out), (.3, out), (.4, rest), (.8, rest)), g.START)

    def test_pointer_ignores_palm_size_change(self):
        """伸出食指时手掌看起来会变小，鼠标不能因此往右下跑。"""
        a, b = point(x=.08, y=.06), point(x=.08, y=.06, pitch=35)
        frames = BEGIN + path(O, (.3, a), (.5, a), (.4, b), (.4, b))
        play(frames)
        seen = [pts for _, pts, _ in views(frames, .6)]
        start = len(BEGIN) + len(path(O, (.3, a), (.5, a)))
        real = (seen[-1][g.INDEX_TIP] - seen[start][g.INDEX_TIP]) / g.palm_size(seen[-1])
        for i in (0, 1):
            self.assertLess(abs(sum(m[i] for m in moves) - real[i]), .35)

    def test_two_hand_zoom(self):
        for a, b, sign in ((.07, .16, 1), (.16, .08, -1)):
            hands = mirrored(a, (.3, pinched, a, {}), (.3, pinched, a, {}), (.8, pinched, b, {}), (.3, pinched, b, {}), (.3, pose, b, {}))
            for d in (.4, .7, 1.1):
                for drop in ((), (55, 56, 60)):
                    names, scroll, zoom = play_both(*hands, d, drop=drop)
                    self.assertEqual((names, scroll), ([g.START] * 2, 0))
                    self.assertGreater(zoom * sign, .8)

    def test_two_hands_moving_together_do_not_zoom(self):
        a = .1
        hands = mirrored(a, (.3, pinched, a, {}), (.3, pinched, a, {}), (.6, pinched, a, {"y": .08}), (.4, pinched, a, {"y": -.05}), (.3, pose, a, {}))
        self.assertEqual(play_both(*hands), ([g.START] * 2, 0, 0))

    def test_hand_left_pinching_after_zoom_does_not_scroll(self):
        right, left = mirrored(.08, (.3, pinched, .08, {}), (.3, pinched, .08, {}), (.6, pinched, .15, {}))
        right += path(right[-1], (.2, pose(x=.15)), (1, pose(x=.15)))
        left += path(left[-1], (.4, pinched(x=-.15)), (.8, pinched(x=-.15, y=.1)))
        names, scroll, zoom = play_both(right, left)
        self.assertEqual(scroll, 0)
        self.assertGreater(zoom, .5)

    def test_one_hand_scrolls_while_other_is_open(self):
        right = BEGIN + path(O, (.3, pinched()), (.2, pinched()), (.6, pinched(y=.1)), (.3, pinched(y=.1)))
        left = hold(len(right) / 30, pose(x=-.2))[:len(right)]
        _, scroll, zoom = play_both(right, left)
        self.assertGreater(scroll, .6)
        self.assertEqual(zoom, 0)

    def test_fist_with_index_sticking_out_stops(self):
        loose = pose(index=.57, middle=1, ring=1, pinky=1, pinch=1)
        for before in (O, pinched()):
            self.check(BEGIN + path(O, (.3, before), (.4, before), (.25, loose), (.5, loose)), g.START, g.STOP)

    def test_bending_the_pointing_finger_briefly_does_not_stop(self):
        p, bent = point(press=1), pose(index=.57, middle=1, ring=1, pinky=1, pinch=1)
        self.check(BEGIN + path(O, (.3, p), (.8, p), (.15, bent), (.3, bent), (.15, p), (.5, p)), g.START)

    def start_time(self, frames, distance, noise=1.5):
        """带摄像头像素抖动，返回什么时候开始识别；没开始就是 None。"""
        tracker, rng = g.Tracker(), np.random.default_rng(3)
        for t, pts, world in views(frames, distance):
            for *_, events in tracker.update(t, [("Right", .9, pts + rng.normal(0, noise, pts.shape), world)]):
                if any(name == g.START for name, _ in events):
                    return t
        return None

    def test_starts_quickly_near_and_far(self):
        for d in (.25, .5, 1, 2, 3):
            self.assertLess(self.start_time(path(pose(y=.15 * d), (.4, O), (2, O)), d) or 99, .85, d)

    def test_starts_while_waving(self):
        """人会晃手示意“看这里”，越晃越认不出来就反了。"""
        a, b = pose(x=-.07), pose(x=.07)
        for d in (.4, .8, 1.5):
            self.assertLess(self.start_time(path(a, *[(.2, b), (.2, a)] * 5), d) or 99, .9, d)

    def test_tilted_palm_needs_longer(self):
        """歪着的手掌也能开始，只是要多等一会儿：平时放松的手常常是歪着张开的。"""
        def tilted(seconds):
            frames = []
            for t, pts, world in views(hold(seconds), .5):
                x, y = pts[:, 0] - 320, pts[:, 1] - 240
                a = np.radians(80)
                pts = np.stack([320 + x * np.cos(a) - y * np.sin(a), 240 + x * np.sin(a) + y * np.cos(a)], axis=1)
                frames.append((t, pts, world))
            tracker = g.Tracker()
            return [name for t, pts, world in frames
                    for *_, events in tracker.update(t, [("Right", .9, pts, world)]) for name, _ in events]

        self.assertEqual(tilted(.5), [])
        self.assertEqual(tilted(1), [g.START])

    def test_letting_go_after_fist_does_not_restart(self):
        away = pose(index=.4, middle=.5, ring=.6, pinky=.6, y=.3, pitch=30)
        self.check(BEGIN + path(O, (.2, fist()), (.5, fist()), (.15, O), (.25, O), (.3, away), (1, away)), g.START, g.STOP)

    def test_long_press_is_one_click(self):
        p, q = point(), point(press=1)
        self.check(BEGIN + path(O, (.3, p), (.6, p), (.15, q), (1.5, q), (.15, p), (.5, p)), g.START, g.CLICK)

    def test_pointing_without_press_never_clicks(self):
        p, slow = point(), point(press=.9)
        self.check(BEGIN + path(O, (.3, p), (1, p), (.6, point(x=.08, y=-.03)), (2.5, slow), (.5, slow)), g.START)

    def test_fist_or_open_after_pointing_is_not_a_click(self):
        for sec in (.12, .2, .4):
            self.check(BEGIN + path(O, (.3, point()), (.6, point()), (sec, fist()), (.5, fist())), g.START, g.STOP)
            self.check(BEGIN + path(O, (.3, point()), (.6, point()), (sec, O), (.5, O)), g.START)

    def test_pointer_follows_and_holds_still(self):
        p, q = point(x=-.04), point(x=.05, y=-.03)
        for left in (False, True):
            play(BEGIN + path(O, (.3, p), (.5, p), (.5, q), (.6, q)), left=left)
            self.assertGreater(sum(m[0] for m in moves), .7)
            self.assertLess(sum(m[1] for m in moves), -.2)
            play(BEGIN + path(O, (.3, p), (.8, p)), left=left)
            settled = sum(abs(m[0]) + abs(m[1]) for m in moves)
            play(BEGIN + path(O, (.3, p), (3.8, p)), left=left)
            self.assertLess(sum(abs(m[0]) + abs(m[1]) for m in moves) - settled, .1)

    def test_pointer_stays_put_while_pressing(self):
        """按大拇指时食指会跟着歪一点，鼠标不能跑。"""
        p, q = point(), point(press=1, roll=4, y=.004)
        base = BEGIN + path(O, (.3, p), (.8, p))
        play(base)
        before = [sum(m[i] for m in moves) for i in (0, 1)]
        names, _ = play(base + path(p, (.12, q), (.1, q)))
        after = [sum(m[i] for m in moves) for i in (0, 1)]
        self.assertEqual(names, [g.START, g.CLICK])
        self.assertLess(max(abs(a - b) for a, b in zip(after, before)), .05)

    def test_flickering_left_right_label(self):
        self.check(BEGIN + path(O, (.2, fist()), (.5, fist())), g.START, g.STOP, flip_label=True)

    def test_two_hands(self):
        """两只手互不影响；都捏住时不滚动。"""
        def both(left, right):
            tracker, names = g.Tracker(), []
            for (t, p1, w1), (_, p2, w2) in zip(views(left, left=True), views(right)):
                for side, _, events in tracker.update(t, [("Left", .9, p1 - [150, 0], w1),
                                                          ("Right", .9, p2 + [150, 0], w2)]):
                    names += [(side, e[0]) for e in events if e[0] != g.START]
            return names
        self.assertEqual(both(hold(2), BEGIN + path(O, (.2, fist()), (.8, fist()))), [("Right", g.STOP)])
        p = BEGIN + path(O, (.2, pinched()), (.2, pinched()), (.6, pinched(y=.1)))
        self.assertEqual(both(p, p), [])


if __name__ == "__main__":
    unittest.main()
