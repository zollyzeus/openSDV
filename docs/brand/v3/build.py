"""Generate the openSDV v3 icon/mark SVGs (dark, light and one-colour variants)."""
AMBER, DEEP_AMBER, NAVY, OFFWHITE = '#F7A823', '#C97800', '#0B1530', '#E4EAF8'

def mark(ring, spokes, chip, pins, tick, small=False):
    # small=True: heavier strokes and bigger hub for 64px and below
    if small:
        cy, r, rw, sw = 540, 340, 120, 80
        spk = f'<line x1="410" y1="{cy}" x2="230" y2="{cy}"/><line x1="614" y1="{cy}" x2="794" y2="{cy}"/><line x1="512" y1="{cy+100}" x2="512" y2="800"/>'
        hub = (f'<rect x="392" y="420" width="240" height="240" rx="56" fill="{chip}"/>'
               f'<path d="M448 546 L494 592 L578 498" fill="none" stroke="{tick}" stroke-width="46" stroke-linecap="round" stroke-linejoin="round"/>')
        return (f'  <circle cx="512" cy="512" r="{r}" fill="none" stroke="{ring}" stroke-width="{rw}"/>\n'
                f'  <g stroke="{spokes}" stroke-width="{sw}" stroke-linecap="round">{spk}</g>\n  {hub}\n')
    return f'''  <!-- steering-wheel ring -->
  <circle cx="512" cy="512" r="300" fill="none" stroke="{ring}" stroke-width="64"/>
  <!-- spokes = bus lines -->
  <g stroke="{spokes}" stroke-width="34" stroke-linecap="round">
    <line x1="422" y1="512" x2="236" y2="512"/><line x1="602" y1="512" x2="788" y2="512"/><line x1="512" y1="602" x2="512" y2="788"/>
  </g>
  <!-- hub = virtual ECU chip with test-passed tick -->
  <g fill="{pins}">
    <rect x="452" y="398" width="18" height="30" rx="6"/><rect x="503" y="398" width="18" height="30" rx="6"/><rect x="554" y="398" width="18" height="30" rx="6"/>
  </g>
  <rect x="422" y="422" width="180" height="180" rx="40" fill="{chip}"/>
  <path d="M464 516 L498 550 L560 482" fill="none" stroke="{tick}" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/>
'''

def mono(color):
    # one colour: the tick is knocked out of the chip so it works on any background
    return f'''  <mask id="knock"><rect width="1024" height="1024" fill="#fff"/>
    <path d="M464 516 L498 550 L560 482" fill="none" stroke="#000" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/></mask>
  <circle cx="512" cy="512" r="300" fill="none" stroke="{color}" stroke-width="64"/>
  <g stroke="{color}" stroke-width="34" stroke-linecap="round">
    <line x1="422" y1="512" x2="236" y2="512"/><line x1="602" y1="512" x2="788" y2="512"/><line x1="512" y1="602" x2="512" y2="788"/>
  </g>
  <g fill="{color}" mask="url(#knock)">
    <rect x="452" y="398" width="18" height="30" rx="6"/><rect x="503" y="398" width="18" height="30" rx="6"/><rect x="554" y="398" width="18" height="30" rx="6"/>
    <rect x="422" y="422" width="180" height="180" rx="40"/>
  </g>
'''

def svg(body, tile=None):
    t = ''
    if tile == 'dark':
        t = ('  <defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0E1B3D"/>'
             '<stop offset="1" stop-color="#050915"/></linearGradient></defs>\n  <rect width="1024" height="1024" rx="224" fill="url(#bg)"/>\n')
    elif tile == 'dark_flat':
        t = f'  <rect width="1024" height="1024" rx="224" fill="{NAVY}"/>\n'
    elif tile == 'light':
        t = '  <rect width="1024" height="1024" rx="224" fill="#FFFFFF"/>\n'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">\n  <title>openSDV</title>\n{t}{body}</svg>\n'

DARK = dict(ring=AMBER, spokes=OFFWHITE, chip=AMBER, pins='#FFD27A', tick=NAVY)
LIGHT = dict(ring=DEEP_AMBER, spokes=NAVY, chip=AMBER, pins=NAVY, tick=NAVY)
files = {
    'opensdv_icon.svg': svg(mark(**DARK), 'dark'),
    'opensdv_icon_light.svg': svg(mark(**LIGHT), 'light'),
    'opensdv_icon_small.svg': svg(mark(**DARK, small=True), 'dark_flat'),
    'opensdv_icon_small_light.svg': svg(mark(**LIGHT, small=True), 'light'),
    'opensdv_mark_on_dark.svg': svg(mark(**DARK)),
    'opensdv_mark_on_light.svg': svg(mark(**LIGHT)),
    'opensdv_mark_mono_navy.svg': svg(mono(NAVY)),
    'opensdv_mark_mono_amber.svg': svg(mono(AMBER)),
    'opensdv_mark_mono_white.svg': svg(mono('#FFFFFF')),
}
for name, content in files.items():
    open(name, 'w').write(content)

LOCKUP = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1520 600" width="1520" height="600">
  <title>openSDV</title>
  <rect width="1520" height="600" fill="{bg}"/>
  <!-- the wheel stands in for the "o" of open -->
  <image href="{mark}" x="96" y="227" width="196" height="196"/>
  <text x="272" y="390" font-family="Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif" font-size="230" fill="{text}" letter-spacing="-4"><tspan font-weight="300">pen</tspan><tspan font-weight="800" fill="{sdv}">SDV</tspan></text>
  <text x="140" y="500" font-family="Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif" font-size="50" fill="{tag}" letter-spacing="2">AI-native automotive simulation · virtual ECUs · test</text>
</svg>
'''
open('opensdv_lockup.svg', 'w').write(LOCKUP.format(bg='#07090F', mark='opensdv_mark_on_dark.svg', text=OFFWHITE, sdv=AMBER, tag='#8A97B8'))
open('opensdv_lockup_light.svg', 'w').write(LOCKUP.format(bg='#FFFFFF', mark='opensdv_mark_on_light.svg', text=NAVY, sdv=DEEP_AMBER, tag='#4A5675'))
