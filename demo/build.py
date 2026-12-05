"""Builds demo/demo.mp4: narration (macOS say, voice Samantha) from script.md, slides with Pillow,
explorer screenshots from demo/shots, assembled with ffmpeg so each slide holds for its narration.
Run: /opt/homebrew/bin/python3 demo/build.py   (needs Pillow, ffmpeg, macOS say)"""
import os, re, subprocess
from PIL import Image, ImageDraw, ImageFont

H = os.path.dirname(os.path.abspath(__file__))
WK = os.path.join(H, "work"); os.makedirs(WK, exist_ok=True)
SH = os.path.join(H, "shots")
W, HT = 1920, 1080
BG = (10, 14, 20); PANEL = (17, 24, 33); FG = (230, 237, 243); MUTE = (125, 138, 153); LINE = (42, 53, 67)
GREEN = (74, 222, 128); RED = (248, 113, 113); CYAN = (56, 189, 248); AMBER = (251, 191, 36)

def F(sz, b=False): return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", sz, index=1 if b else 0)
def M(sz, b=False): return ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", sz, index=1 if b else 0)

def new():
    im = Image.new("RGB", (W, HT), BG); return im, ImageDraw.Draw(im)

def head(d, kicker, title, color=CYAN, size=64):
    d.text((96, 70), kicker, font=F(26, True), fill=color)
    d.text((96, 112), title, font=F(size, True), fill=FG)

def box(d, xy, fill=PANEL, outline=LINE, r=18, w=2):
    d.rounded_rectangle(xy, radius=r, fill=fill, outline=outline, width=w)

def wrap(d, text, font, maxw):
    out, line = [], ""
    for wd in text.split():
        t = (line + " " + wd).strip()
        if d.textlength(t, font=font) <= maxw: line = t
        else: out.append(line); line = wd
    return out + [line]

def para(d, x, y, text, font, fill, maxw, lead=1.3):
    for ln in wrap(d, text, font, maxw):
        d.text((x, y), ln, font=font, fill=fill); y += int(font.size * lead)
    return y

def arrow(d, x0, y0, x1, y1, color=CYAN, w=6):
    d.line((x0, y0, x1 - 18, y1), fill=color, width=w)
    d.polygon([(x1, y1), (x1 - 26, y1 - 16), (x1 - 26, y1 + 16)], fill=color)

def shot(name, marks=()):
    im = Image.open(os.path.join(SH, name)).convert("RGB")
    d = ImageDraw.Draw(im)
    for m in marks: d.rounded_rectangle(m, radius=8, outline=AMBER, width=4)
    return im

def stack(im, x0, x1, bands, gap=14):
    parts = [im.crop((x0, a, x1, b)) for a, b in bands]
    h = sum(p.height for p in parts) + gap * (len(parts) - 1)
    out = Image.new("RGB", (x1 - x0, h), BG); y = 0
    for p in parts: out.paste(p, (0, y)); y += p.height + gap
    return out

def paste_fit(im, pic, x, y, maxw, maxh):
    s = min(maxw / pic.width, maxh / pic.height)
    pic = pic.resize((int(pic.width * s), int(pic.height * s)), Image.LANCZOS)
    d = ImageDraw.Draw(im); d.rounded_rectangle((x - 6, y - 6, x + pic.width + 6, y + pic.height + 6), radius=10, outline=LINE, width=2)
    im.paste(pic, (x, y)); return pic.size

# ---------------- slides ----------------
def s1():
    im, d = new(); head(d, "THE PROBLEM", "Allocators follow utilization.", RED, 84)
    d.text((96, 220), "Into the trap.", font=F(84, True), fill=RED)
    rows = [("Market A", 41, MUTE, "ordinary borrowing"), ("Market B", 56, MUTE, "ordinary borrowing"), ("Market C", 100, RED, "collateral broken, oracle still says $1")]
    y = 400
    for name, u, c, note in rows:
        d.text((96, y + 8), name, font=F(34, True), fill=FG)
        box(d, (300, y, 1000, y + 64), PANEL, LINE, 12)
        d.rounded_rectangle((300, y, 300 + int(700 * u / 100), y + 64), radius=12, fill=c)
        d.text((1020, y + 10), f"{u}%", font=F(38, True), fill=c)
        d.text((300, y + 76), note, font=F(26), fill=MUTE)
        y += 150
    d.text((96, 880), "Highest demand wins the money.", font=F(40, True), fill=FG)
    d.line((1215, 732, 1160, 732), fill=RED, width=6); d.polygon([(1130, 732), (1156, 716), (1156, 748)], fill=RED)
    d.text((1020, 776), "fresh money", font=F(26, True), fill=RED)
    box(d, (1230, 360, 1824, 880), PANEL, LINE, 24)
    d.text((1270, 400), "$6M+", font=F(190, True), fill=RED)
    para(d, 1270, 640, "routed into the failing Resolv markets within hours of the March 2026 exploit", F(34), FG, 520)
    d.text((1270, 800), "Chaos Labs, 2026-03-23", font=F(28, True), fill=MUTE)
    return im

def s2():
    im, d = new(); head(d, "IT KEEPS HAPPENING", "Three documented failures", RED)
    cards = [("$1.07", "the price feed's value for sdeUSD while the token traded for pennies, until the feed stopped and the loan could never be liquidated", "Bitquery, 2026-09-23"),
             ("79 wallets", "borrowed $8.5M of USDC against Resolv tokens in three days, against feeds that never moved", "Bitquery, 2026-09-23"),
             ("58 of 275", "Morpho markets stuck, $7.70M written off, GUARD/USDC and REMIT/USDC on Base stuck since 2026-11-05", "morphowatch.com/bad-debt, snapshot 2026-11-30")]
    x = 96
    for big, txt, src in cards:
        box(d, (x, 290, x + 540, 880), PANEL, LINE, 24)
        d.text((x + 40, 330), big, font=F(88, True), fill=RED)
        para(d, x + 40, 470, txt, F(32), FG, 460)
        para(d, x + 40, 790, src, F(26, True), MUTE, 460)
        x += 576
    return im

def bar(d, x, y, w, frac, color, label, val):
    box(d, (x, y, x + w, y + 46), PANEL, LINE, 10)
    d.rounded_rectangle((x, y, x + int(w * frac), y + 46), radius=10, fill=color)
    d.text((x + 16, y + 6), label, font=F(26, True), fill=BG if color != MUTE else FG)
    d.text((x + w + 20, y + 4), val, font=M(34, True), fill=FG)

def s3():
    im, d = new(); head(d, "THE MODEL", "Trained on what actually got stuck")
    lo = 0.5
    def fr(v): return (v - lo) / (1 - lo)
    d.text((96, 270), "Held-out collateral, AUC", font=F(34, True), fill=MUTE)
    y = 330
    for title, a, b in [("All stuck days vs healthy days", 0.9865, 0.9636), ("The 7 days before a market got stuck", 0.9574, 0.8722)]:
        d.text((96, y), title, font=F(32), fill=FG); y += 56
        bar(d, 96, y, 780, fr(a), GREEN, "Sift", f"{a:.4f}"); y += 66
        bar(d, 96, y, 780, fr(b), MUTE, "Utilization alone", f"{b:.4f}"); y += 120
    facts = [("4,241", "market-days"), ("408", "markets, Ethereum and Base"), ("54", "markets that really got stuck"), ("4-8-1", "network, integer weights")]
    y = 270
    for big, txt in facts:
        box(d, (1130, y, 1824, y + 140), PANEL, LINE, 18)
        d.text((1160, y + 28), big, font=F(64, True), fill=CYAN)
        para(d, 1420, y + 38, txt, F(28), FG, 380)
        y += 160
    d.text((96, 900), "Split by collateral asset: no test collateral was seen in training.", font=F(32), fill=MUTE)
    return im

def s4():
    im, d = new(); head(d, "HOW IT WORKS", "Origin events in, callback out")
    box(d, (96, 260, 600, 860), PANEL, LINE, 24)
    d.text((130, 290), "BASE SEPOLIA", font=F(24, True), fill=MUTE); d.text((130, 326), "Origin events", font=F(40, True), fill=FG)
    for i, (a, b) in enumerate([("Morpho Blue", "Supply, Withdraw, Borrow, Repay, AccrueInterest"), ("Uniswap v3 pools", "Swap: the collateral's real price"), ("Market oracles", "PriceSet: the price Morpho uses")]):
        yy = 410 + i * 140
        d.text((130, yy), a, font=F(32, True), fill=CYAN); para(d, 130, yy + 44, b, F(25), FG, 440)
    box(d, (700, 230, 1220, 890), (14, 30, 44), CYAN, 24, 3)
    d.text((734, 262), "REACTIVE LASNA", font=F(24, True), fill=CYAN); d.text((734, 298), "SiftReactive.react()", font=M(36, True), fill=FG)
    for i, (a, b) in enumerate([("1  Update", "util, util change, oracle premium, LLTV"), ("2  Score", "4-8-1 network on every market"), ("3  Decide", "risk past the exit line: move the money")]):
        yy = 390 + i * 150
        box(d, (734, yy, 1186, yy + 120), PANEL, LINE, 14)
        d.text((758, yy + 14), a, font=F(34, True), fill=GREEN); para(d, 758, yy + 62, b, F(25), FG, 410)
    box(d, (1320, 260, 1824, 860), PANEL, LINE, 24)
    d.text((1354, 290), "BASE SEPOLIA", font=F(24, True), fill=MUTE); d.text((1354, 326), "Callback", font=F(40, True), fill=FG)
    d.text((1354, 410), "SiftVault.rebalance()", font=M(30, True), fill=CYAN)
    para(d, 1354, 470, "Withdraws from the trap market, supplies the safest market.", F(28), FG, 440)
    d.text((1354, 640), "Only the callback proxy acting for", font=F(25), fill=MUTE); d.text((1354, 674), "the Sift reactive contract can call it.", font=F(25), fill=MUTE)
    arrow(d, 610, 560, 700, 560, CYAN); arrow(d, 1230, 560, 1320, 560, CYAN)
    d.text((614, 590), "events", font=F(22, True), fill=CYAN); d.text((1226, 590), "callback", font=F(22, True), fill=CYAN)
    return im

def s5():
    im, d = new(); head(d, "LIVE RUN  1 OF 3  ORIGIN EVENT  BASE SEPOLIA", "A borrower drains market 2 behind a $1 oracle")
    pic = stack(shot("base_drain.png", [(630, 478, 850, 514), (630, 736, 1420, 766)]), 280, 1640, [(250, 330), (395, 915)])
    paste_fit(im, pic, 96, 215, 1728, 750)
    d.text((96, 1012), "Block 67,824,448  |  2026-12-05 16:05:58 UTC  |  60,100 tUSD borrowed from market 2", font=M(30, True), fill=AMBER)
    return im

def s6():
    im, d = new(); head(d, "LIVE RUN  2 OF 3  REACTIVE TRANSACTION  LASNA", "react() scores all three markets")
    pic = stack(shot("lasna_react.png", [(718, 348, 830, 372), (734, 900, 1310, 924)]), 224, 1696, [(76, 106), (146, 172), (320, 372), (490, 512), (705, 945)], 10)
    paste_fit(im, pic, 96, 200, 1728, 520)
    cards = [("Market 0", "util 36.4%", "-3.56", GREEN, "stays"), ("Market 1", "util 36.4%", "-3.56", GREEN, "stays"), ("Market 2", "util 91%, oracle gap at the cap", "-1.70", RED, "past the -2.5 exit line: 100% out")]
    x = 96
    for n, f, r, c, o in cards:
        box(d, (x, 740, x + 560, 975), PANEL, c, 18, 3)
        d.text((x + 28, 758), n, font=F(34, True), fill=FG)
        d.text((x + 28, 804), f, font=F(24), fill=MUTE)
        d.text((x + 28, 840), r, font=F(64, True), fill=c)
        d.text((x + 28, 930), o, font=F(26, True), fill=c)
        x += 584
    d.text((96, 1012), "Block 10,024,847  |  same second as the drain  |  3 scores, 1 callback requested", font=M(28, True), fill=AMBER)
    return im

def s7():
    im, d = new(); head(d, "LIVE RUN  3 OF 3  CALLBACK  BASE SEPOLIA", "The vault moves 9,900 tUSD out of market 2")
    pic = stack(shot("base_cb.png", [(630, 478, 850, 514), (634, 832, 1424, 898)]), 280, 1640, [(250, 330), (395, 915)])
    paste_fit(im, pic, 96, 215, 1728, 750)
    d.text((96, 1012), "Block 67,824,455  |  2026-12-05 16:05:59 UTC  |  7 blocks and 1 second after the drain", font=M(30, True), fill=AMBER)
    return im

def s8():
    im, d = new(); head(d, "THE FULL LOOP", "Origin event, reactive transaction, callback", GREEN)
    nodes = [("Origin event", "drain borrow", "Base block 67,824,448", "16:05:58 UTC", RED), ("Reactive tx", "react() scores, requests callback", "Lasna block 10,024,847", "16:05:58 UTC", CYAN), ("Callback", "SiftVault.rebalance()", "Base block 67,824,455", "16:05:59 UTC", GREEN)]
    x = 96
    for i, (a, b, c, t, col) in enumerate(nodes):
        box(d, (x, 250, x + 480, 520), PANEL, col, 20, 3)
        d.text((x + 28, 272), a, font=F(40, True), fill=col); d.text((x + 28, 330), b, font=F(28), fill=FG)
        d.text((x + 28, 410), c, font=M(28, True), fill=FG); d.text((x + 28, 456), t, font=M(28), fill=MUTE)
        if i < 2: arrow(d, x + 492, 385, x + 596, 385, MUTE)
        x += 600
    d.text((96, 560), "7 blocks, 1 second", font=F(76, True), fill=AMBER)
    d.text((96, 660), "Vault position per market, tUSD", font=F(30, True), fill=MUTE)
    data = [("Market 0", 10000, 19900), ("Market 1", 10000, 10000), ("Market 2", 10000, 100)]
    y = 720; sc = 700 / 20000
    for n, b, a in data:
        d.text((96, y + 6), n, font=F(30, True), fill=FG)
        d.rounded_rectangle((280, y, 280 + int(b * sc), y + 34), radius=8, fill=LINE)
        d.text((280 + int(b * sc) + 12, y + 2), f"before {b:,}", font=M(24), fill=MUTE)
        d.rounded_rectangle((280, y + 40, 280 + max(6, int(a * sc)), y + 74), radius=8, fill=GREEN if a >= b else RED)
        d.text((280 + max(6, int(a * sc)) + 12, y + 42), f"after {a:,}", font=M(24, True), fill=FG)
        y += 100
    return im

def s9():
    im, d = new(); head(d, "TESTS", "forge test: 5 passed, 0 failed", GREEN)
    d.text((96, 205), "Fork tests on real Morpho Blue and real Uniswap v3, Base Sepolia", font=F(30), fill=MUTE)
    rows = [("test_onchainInferenceMatchesTrainingCode", "Solidity output equals the Python reference exactly"),
            ("test_calmMarketsDoNotMove", "ordinary markets, a day of trading: no callback"),
            ("test_trapMarketIsEmptiedIntoSafestMarket", "broken collateral, stale oracle, drain: vault leaves"),
            ("test_honestHighUtilizationIsNotATrap", "91% utilization with an honest oracle: money stays"),
            ("test_onlyOurReactiveCanMoveMoney", "any other caller reverts")]
    y = 280
    for n, t in rows:
        box(d, (96, y, 1824, y + 124), PANEL, LINE, 16)
        d.rounded_rectangle((126, y + 38, 226, y + 86), radius=10, fill=GREEN); d.text((176, y + 62), "PASS", font=F(28, True), fill=BG, anchor="mm")
        d.text((260, y + 20), n, font=M(34, True), fill=FG); d.text((260, y + 72), t, font=F(30), fill=MUTE)
        y += 144
    return im

def s10():
    im, d = new(); d.text((96, 150), "Sift", font=F(220, True), fill=FG)
    d.text((96, 420), "A neural network inside a Reactive contract.", font=F(54, True), fill=CYAN)
    d.text((96, 500), "It reads events, scores every market, and moves the money.", font=F(40), fill=FG)
    rows = [("Repo", "github.com/kaverimeshram/sift-reactive"), ("Lasna", "SiftReactive  0x7daa96A926f309bA85F4BbE96bAB8e185d37171f"), ("Base Sepolia", "SiftVault  0xC38aD0cBf75ed25ef421c7E47D01036f6F3f64dA")]
    y = 650
    for a, b in rows:
        d.text((96, y), a, font=F(30, True), fill=MUTE); d.text((330, y), b, font=M(30, True), fill=FG); y += 70
    d.text((96, 920), "Reactive Meets AI", font=F(34, True), fill=GREEN)
    return im

SLIDES = [s1, s2, s3, s4, s5, s6, s7, s8, s9, s10]

def narration():
    txt = open(os.path.join(H, "script.md")).read()
    blocks = re.split(r"^## \d+\..*$", txt, flags=re.M)[1:]
    return [b.strip() for b in blocks]

def run(*a): subprocess.run(a, check=True, capture_output=True)

def dur(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], check=True, capture_output=True, text=True).stdout)

if __name__ == "__main__":
    nar = narration(); assert len(nar) == len(SLIDES), (len(nar), len(SLIDES))
    wavs, imgs = [], []
    for i, (fn, text) in enumerate(zip(SLIDES, nar)):
        png = os.path.join(WK, f"s{i+1}.png"); fn().save(png)
        txt = os.path.join(WK, f"s{i+1}.txt"); open(txt, "w").write(text)
        aiff = os.path.join(WK, f"s{i+1}.aiff"); run("say", "-v", "Samantha", "-r", "195", "-o", aiff, "-f", txt)
        wav = os.path.join(WK, f"s{i+1}.wav")
        run("ffmpeg", "-y", "-i", aiff, "-af", "volume=0.85,apad=pad_dur=0.5", "-ar", "44100", "-ac", "1", wav)
        wavs.append(wav); imgs.append((png, dur(wav)))
    open(os.path.join(WK, "wavs.txt"), "w").write("".join(f"file '{w}'\n" for w in wavs))
    narr = os.path.join(WK, "narration.wav")
    run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(WK, "wavs.txt"), "-c", "copy", narr)
    lst = "".join(f"file '{png}'\nduration {d:.6f}\n" for png, d in imgs) + f"file '{imgs[-1][0]}'\n"
    open(os.path.join(WK, "imgs.txt"), "w").write(lst)
    out = os.path.join(H, "demo.mp4")
    run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(WK, "imgs.txt"), "-i", narr, "-r", "15", "-c:v", "libx264", "-preset", "veryfast",
        "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out)
    print("built", out, "narration %.2fs" % dur(narr), "video %.2fs" % dur(out))
