"""Filling in an application form that is open in the browser.

Three steps, each small enough to check:

1. READ: a script lists the fields of the page (what each is called, its kind, whether it
   already holds something). It never sends back what you typed, only "filled" or "empty".
2. plan(): plain rules decide what each field is. Your own details go in as they are saved;
   an open question is handed to form_answers (one Claude call, from your CV); everything
   else is left to you, with the reason.
3. FILL: a script writes the values into fields that are still empty and outlines them, so
   you can see what was done.

A list, a pair of radio buttons or a menu drawn by the page is a "choice": plan() lists them
and form_choices decides them. The CHOOSE script then presses exactly three kinds of thing:
what opens a menu, an entry of a menu, a radio button.

What is never done here: no button is pressed, no box is ticked, no file is attached, no
password, payment or personal-status field is touched, and the form is never sent. Sending
is yours.
"""
from __future__ import annotations

import calendar
import functools
import json
import os
import re
import sys
import unicodedata
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit

from . import details, email_client, form_answers, form_sensitive, mailhosts, places, textfmt

MAX_FIELDS = 200
MAX_HEADINGS, MAX_HEADING = 4, 160           # the headings over a field that a page script reports, and their length
MAX_NAMES = 4                                # the long names of one field that a page script reports
MAX_LINES, MAX_LONG = 12, 3                  # the lines over a group of radio buttons that a page script reports: short, and over MAX_QUESTION
MAX_QUESTION = 200                           # more words than this are no question of a group of radio buttons
MAX_WHOLE = 1000                             # a long text the privacy rule reads: of a longer one its start and its end
_MARK = re.compile(r"__([A-Z]+)__")          # where a script takes a value


def with_values(script: str, **values: Any) -> str:
    """The script with each `__NAME__` in it replaced by that value, written as JSON: data from a page or from a
    person goes in as data and never becomes code."""
    # one pass over the script as written: a value that holds a mark such as "__URL__" is never filled in again
    return _MARK.sub(lambda m: json.dumps(values[m.group(1).lower()]) if m.group(1).lower() in values else m.group(0), script)



FORM_REFUSED = "The page did not answer the way a page with a form does. Reload it and ask me again."


def page_reply(text: str, refused: str = "") -> dict[str, Any] | None:
    """What a script gave back, as an object. A page may answer anything: an answer that is not a JSON object
    raises ValueError(refused) when a message is given, else it is None."""
    try:
        data = json.loads(text or "")
    except ValueError:
        data = None
    if isinstance(data, dict):
        return data
    if refused:
        raise ValueError(refused)
    return None


# The only tick boxes the assistant ticks: "I currently work here" for a job that goes on, and "I am fluent in this
# language". One set of words for the page scripts (READ, CHOOSE) and for plan(): whole phrases, not loose words, so
# "Keep me up to date", "I currently require visa sponsorship" or "I have a current driving licence" are never ticked.
_TICK_END = r"[\s.*]*(?:\(?required\)?[\s.*]*)?$"                # "I currently work here *", "... (required)"
CURRENT_BOX_WORDS = (r"^\s*(?:i (?:am )?(?:currently |still )?work(?:ing)? (?:at|for) this company"
                     r"|i am (?:currently |still )?employed (?:here|there)"
                     r"|i (?:am )?(?:currently |still )?work(?:ing)? (?:here|there)"
                     r"|(?:currently|still) (?:work(?:ing)?|employed)(?: (?:here|there|at this company|for this company))?"
                     r"|current|currently|present|ongoing|till now|until now|to date|still working"
                     r"|(?:current|present) (?:job|role|position|employer)|this is my current (?:job|role|position|employer)"
                     r"|(?:until|till) (?:now|present))(?: now| currently)?" + _TICK_END)
FLUENT_WORDS = r"^\s*(?:i am fluent(?: in this language)?|fluent in this language|i speak this language fluently|(?:i am a )?native speaker)" + _TICK_END
# German splits the verb around its object: "Ich stimme der Datenverarbeitung zu", "Willigen Sie in … ein?", also with
# "du" and "ihr": "Stimmst du … zu?", "Stimmt ihr … zu?", "Willigst du … ein?". A word window, not a capped filter: an
# object is a few words, so "zu" up to ten words after the verb counts. Linear: \s and \S never match the same sign, so
# each word is read one way, the verb's endings are fixed words before a \b, and the window is fixed. "Stimmen Sie der
# Aussage zu: …" in a skills question counts too – the person answers it.
_GERMAN_SPLIT_CONSENT = r"\bstimm(?:e|en|st|t)\b(?:\s+\S+){0,10}?\s+zu\b|\bwillig(?:e|en|st|t)\b(?:\s+\S+){0,10}?\s+ein\b"
# Words that give consent in your name: the assistant never answers them, whatever kind of field asks (#83). Written so
# that Python and the page's JavaScript read them alike (no inline flags, no "/"); both read them case-blind.
# "Do you agree to relocate?", "Would you accept a lower salary?" and "Marketing experience" are questions about you.
CONSENT_WORDS = (r"\bi (?:hereby )?agree\b|\bagree (?:to|with) (?:the |our |these |your )?(?:terms|conditions|polic|privacy|processing"
                 r"|storage|use of|data)|consent|terms (?:and|&) conditions|terms of (?:use|service)|privacy (?:polic|notice|statement)"
                 r"|personal data|\baccept\b[^?]{0,40}\b(?:terms|polic|conditions|agreement|statement)|^[\s*]*do you (?:accept|agree)[\s*?]*$"
                 r"|^[\s*]*(?:i )?(?:accept|agree)[\s*.!]*$|^[\s*]*(?:terms|gdpr|privacy|data protection)[\s*:]*$|\bt ?& ?cs?\b"
                 r"|^[\s*]*(?:i )?confirm[\s*.!]*$|marketing preferences|keep me (?:updated|informed|posted)"
                 r"|share my (?:details|data|information)|\btype yes\b"
                 r"|\backnowledg|\bauthori[sz]e\b|\bcertify\b|to certify|to agree"
                 r"|\bi (?:hereby )?(?:confirm|declare)\b|\bconfirm (?:that|you)\b|background check|\bi have read\b|read and underst"
                 r"|(?:data|details|cv|resume|information|application|profile) on file|permission to (?:store|keep|contact|share|use|process)"
                 r"|\bopt[\s-]?in\b|newsletter|subscribe|marketing (?:e-?mails?|messages|communications?|updates|purposes)|job alerts?"
                 r"|talent (?:community|pool|network)|contact(?:ed)? (?:you|me) (?:about|for|with) (?:future|other|new|similar)"
                 r"|future (?:openings|opportunities|vacancies)|^[\s*]*declaration[\s*:]*$|please confirm (?:all|the above|that)"
                 r"|souhlas|zpracov[áa]n[íi] osobn|prohla[šs]uji|potvrzuji|beru na v[ěe]dom[íi]|obchodn[íi] podm[íi]nky"
                 r"|" + _GERMAN_SPLIT_CONSENT +
                 r"|einwillig|zustimm|einverstanden|ich stimme zu|datenschutz|dsgvo|best[äa]tige|versichere|akzeptiere"
                 r"|nutzungsbedingungen|\bagb\b|acepto|j['’]accepte")
NEVER_TICK_WORDS = (CONSENT_WORDS + r"|agree|terms|privacy|policy|marketing|keep me|notify|\bupdates?\b|alert"
                    r"|sponsor|visa|licen[cs]e|\brequires?\b|authori[sz]|permit|allow|contact|certif|confirm|declar|accept"
                    r"|acknowledg|gdpr|understand|opt.?in|disclos|\bnot\b|\bno longer\b|\bnever\b|former|\?|true|correct|accurate"
                    r"|\bcall|reference|verify|\bsign")

# A list counts as chosen when what it shows is a real entry: not its first line, not a "Select..." line without a value, not a greyed-out one.
_CHOSEN = ("function chosen(el) { var o = el.options[el.selectedIndex]; "
           "return el.selectedIndex > 0 && !!o && !o.disabled && String(o.value) !== ''; }")

# What a person can see of a box (#77, #91), one set of rules for every page script that asks it: shown() says whether the
# browser draws the box at all, trap() whether a text box it draws is out of a person's sight or reach. Robots fill such
# "honeypots", and the page then throws the application away. Lists and radios are often see-through on purpose (a styled
# look over them), so trap() is asked of text boxes and the page's own menus only. (aria-hidden is skipped before this.)
_SEEN = r"""
  // every frame it sits in is drawn too (a box in a frame the page hides is as hidden as the frame)
  function shown(el) {
    for (var k = 0; el && k < 10; k++, el = el.ownerDocument.defaultView.frameElement) {
      var r = el.getBoundingClientRect(), s = el.ownerDocument.defaultView.getComputedStyle(el);
      if (!(r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none')) return false;
    }
    return true;
  }
  // the box a person sees around this one: through a slot into a component, across a shadow root's edge, and out of a frame
  // (a closed shadow root gives no slot: its own scrolled box is not seen, so a field scrolled out in it is left out)
  function up(p) {
    var root = p.getRootNode ? p.getRootNode() : null;
    return p.assignedSlot || p.parentElement || (root && root.host) || (root && root.nodeType === 9 && root.defaultView ? root.defaultView.frameElement : null) || null;
  }
  // how far a box is scrolled from the left end of what it holds: right-to-left content starts on the right and scrolls to negative numbers
  function back(q, s, page) {
    var rtl = s.direction === 'rtl' && (page || /auto|scroll/.test(s.overflowX));
    return q.scrollLeft + (rtl ? q.scrollWidth - q.clientWidth : 0);
  }
  function inset(v, size) { return /%$/.test(v) ? parseFloat(v) * size / 100 : (parseFloat(v) || 0); }
  // a clip-path shape that leaves (almost) nothing of the box: an inset past its middle, a circle or an ellipse of no radius, a
  // polygon with no area. shortcut: a polygon that crosses itself is measured by its signed area
  function cut(kind, args, w, h) {
    if (kind === 'inset') {
      var v = args.split(' round ')[0].trim().split(/\s+/), t = v[0], rt = v[1] || t, b = v[2] || t, l = v[3] || rt;
      return h - inset(t, h) - inset(b, h) < 2 || w - inset(l, w) - inset(rt, w) < 2;
    }
    if (kind === 'circle' || kind === 'ellipse') {
      var radii = args.split(' at ')[0].trim().split(/\s+/), round = Math.sqrt((w * w + h * h) / 2);
      return radii.some(function (r, k) { return /^[\d.]/.test(r) && inset(r, kind === 'circle' ? round : (k ? h : w)) < 1; });
    }
    var pts = args.replace(/^\s*(nonzero|evenodd)\s*,/, '').split(',').slice(0, 200).map(function (pt) {
      var xy = pt.trim().split(/\s+/);
      return [inset(xy[0] || '', w), inset(xy[1] || '', h)];
    }), area = 0;
    for (var i = 0; i < pts.length; i++) { var q = pts[(i + 1) % pts.length]; area += pts[i][0] * q[1] - q[0] * pts[i][1]; }
    return Math.abs(area) / 2 < 4;
  }
  // cut down to nothing: the "visually hidden" class (clip: rect(0 0 0 0), clip-path: inset(50%)), a clip-path shape with no
  // area, or a parent with no width or height that hides what spills out of it. A clip-path that only rounds the corners keeps the box.
  function clipped(p, s, parent) {
    var r = p.getBoundingClientRect(), c = /^rect\(/.test(s.clip) ? s.clip.match(/-?[\d.]+(?=px)/g) : null, shape = /^(inset|circle|ellipse|polygon)\(([^)]*)\)/.exec(s.clipPath);
    if (c && c.length === 4 && /absolute|fixed/.test(s.position) && (c[1] - c[3] < 2 || c[2] - c[0] < 2)) return true;
    if (shape && cut(shape[1], shape[2], r.width, r.height)) return true;
    return parent && !/^(contents|inline)$/.test(s.display) && ((r.width < 2 && s.overflowX !== 'visible') || (r.height < 2 && s.overflowY !== 'visible'));
  }
  // the browser fades it in right now and is done within about 2 s (a step or a window still appearing): the opacity it ends at
  // is one a person sees. A box that only spins, fades for a minute or for ever, fades out, or fades to almost nothing stays see-through.
  // shortcut: a fade done by a script, step by step, still reads as a trap; ask again a moment later
  function fading(p) {
    var all = p.getAnimations ? p.getAnimations() : [];
    for (var i = 0; i < all.length; i++) {
      var a = all[i], e = a.effect, rate = Math.abs(a.playbackRate || 0);
      if (!e || !e.getKeyframes || a.playState !== 'running' || !rate) continue;
      var keys = e.getKeyframes().filter(function (k) { return 'opacity' in k; }), t = e.getTiming();
      if (!keys.length) continue;
      // played backwards (a negative rate, a reverse direction, an even number of turns back and forth) it ends at its first keyframe
      var turns = /alternate/.test(t.direction) && Math.ceil(t.iterations) % 2 === 0;
      var end = keys[(a.playbackRate < 0) !== (/reverse/.test(t.direction) !== turns) ? 0 : keys.length - 1];
      if (!(parseFloat(end.opacity) >= 0.1)) continue;
      var left = (a.playbackRate < 0 ? a.currentTime || 0 : e.getComputedTiming().endTime - (a.currentTime || 0)) / rate;   // played backwards it counts down to 0
      if (isFinite(left) && left <= 2000) return true;
    }
    return false;
  }
  // words the box's own component draws over it (a list's "Select..."): no taller than the box, inside a wrapper around it (up
  // to 3 parents) that holds no other field
  function overlay(el, hit, r) {
    if (!String(hit.textContent || '').trim() || hit.querySelector('input, select, textarea')) return false;
    var h = hit.getBoundingClientRect();
    if (h.height > r.height + 8) return false;
    for (var node = el.parentElement, k = 0; node && k < 3; node = node.parentElement, k++) {
      if (node.querySelectorAll('input:not([type=hidden]), select, textarea').length > 1) return false;
      if (node.contains(hit)) return h.width <= node.getBoundingClientRect().width + 1;
    }
    return false;
  }
  // another box lies over its middle. Its own label (a floating label), words its own component draws over it (a list's
  // "Select..."), and a fixed or sticky bar (a header the page scrolls under) are no cover; a label of another field or a big
  // block of words is. Asked only where a person can see the middle now (null: off the screen, or scrolled out of its sheet).
  function coverHere(el, r) {
    var doc = el.ownerDocument, view = doc.defaultView, cx = r.left + r.width / 2, cy = r.top + r.height / 2, chain = [], q;
    if (cx < 0 || cy < 0 || cx >= view.innerWidth || cy >= view.innerHeight) return null;
    for (q = up(el); q && q.nodeType === 1 && q.ownerDocument === doc; q = up(q)) {
      var s = view.getComputedStyle(q), b = q.getBoundingClientRect();
      if ((s.overflowX !== 'visible' || s.overflowY !== 'visible') && (cx < b.left || cx >= b.right || cy < b.top || cy >= b.bottom)) return null;
      chain.push(q);
    }
    var root = el.getRootNode(), hit = root.elementFromPoint ? root.elementFromPoint(cx, cy) : null, tag = hit ? hit.closest('label') : null;
    if (!hit || hit === el || el.contains(hit)) return false;
    if (tag && (tag.control === el || Array.prototype.indexOf.call(el.labels || [], tag) >= 0)) return false;
    if ((!tag || !tag.control) && overlay(el, hit, r)) return false;
    for (q = hit; q && q.nodeType === 1 && q.ownerDocument === doc && chain.indexOf(q) < 0; q = up(q)) if (/fixed|sticky/.test(view.getComputedStyle(q).position)) return false;
    return true;
  }
  // where a box is scrolled to, read or (with `to`) set the browser's own way: a page may have put its own property on the box
  function scrolled(q, name, to) {
    var own = Object.getOwnPropertyDescriptor(q.ownerDocument.defaultView.Element.prototype, name) || {};
    if (to === undefined) return own.get ? own.get.call(q) : q[name];
    if (own.set) own.set.call(q, to);
  }
  function moved(k) { return scrolled(k[0], 'scrollLeft') !== k[1] || scrolled(k[0], 'scrollTop') !== k[2]; }
  // a box that scrolls smoothly would only start to move, so it jumps for the moment; its own style is put back as it was.
  // The page itself scrolls the way its root element says.
  function jump(k) {
    var doc = k[0].ownerDocument, box = k[0] === doc.scrollingElement ? doc.documentElement : k[0], css = box.style, had = box.hasAttribute('style');
    var smooth = doc.defaultView.getComputedStyle(box).scrollBehavior === 'smooth', value = css.getPropertyValue('scroll-behavior'), rank = css.getPropertyPriority('scroll-behavior');
    if (smooth) css.setProperty('scroll-behavior', 'auto', 'important');
    try {
      scrolled(k[0], 'scrollLeft', k[1]);
      scrolled(k[0], 'scrollTop', k[2]);
    } finally {
      if (smooth) {
        if (value) css.setProperty('scroll-behavior', value, rank); else css.removeProperty('scroll-behavior');
        if (!had && box.hasAttribute('style')) box.removeAttribute('style');       // asked first: the browser writes the emptied attribute only then
      }
    }
  }
  // a box out of the window or of its sheet is scrolled to the middle for the asking, and every scroll is put back at once, each on
  // its own (no frame is drawn in between): a box below the window is never "not covered" unasked. A box no scroll brings into sight,
  // or whose page breaks the asking, is covered.
  function covered(el, r) {
    var view = el.ownerDocument.defaultView, said = coverHere(el, r), kept = [];
    if (said !== null || !view.innerWidth || !view.innerHeight) return !!said;     // a page that is not drawn has no window to ask in
    for (var q = up(el); q && q.nodeType === 1; q = up(q)) kept.push([q, scrolled(q, 'scrollLeft'), scrolled(q, 'scrollTop')]);
    try {
      el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
      said = coverHere(el, el.getBoundingClientRect());
    } catch (e) { said = null; }
    kept.forEach(function (k) {
      try { if (moved(k)) jump(k); } catch (e) { }                                 // the page broke this one: the others still go back
      try { if (moved(k)) k[0].scrollTo({left: k[1], top: k[2], behavior: 'instant'}); } catch (e) { }   // the page replaced the browser's own way
    });
    return said !== false;
  }
  function trap(el) {
    var doc = el.ownerDocument, view = doc.defaultView, page = doc.scrollingElement || doc.documentElement, top = view.getComputedStyle(doc.documentElement);
    var r = el.getBoundingClientRect(), s = view.getComputedStyle(el), w = view.innerWidth, from = r.left + view.scrollX, to = r.right + view.scrollX;
    if (s.pointerEvents === 'none') return true;                                  // no click or tap reaches it
    if ((r.width < 5 || r.height < 5) && el.getAttribute('role') !== 'combobox' && !el.getAttribute('aria-autocomplete')) return true;   // a dot (a list's own search box is drawn that small on purpose)
    // screens away to the side of where the page starts: forms run down the page, never sideways. A right-to-left page starts on
    // the right and cannot scroll further right than that. (A page that is not drawn has no window width to measure by.)
    if (w > 0 && (top.direction === 'rtl' ? from >= w || to <= -w : from >= 2 * w)) return true;
    var x = r.right + back(page, top, true), y = r.bottom + view.scrollY, faint = null, seen = 1;
    // up to the top page, out of every frame: what is see-through or cut off out there hides the box too (scrolls count in its own page)
    for (var p = el; p && p.nodeType === 1; p = up(p)) {
      var ps = p === el ? s : p.ownerDocument.defaultView.getComputedStyle(p);
      if (p !== el && p !== page && p.ownerDocument === doc) { x += back(p, ps, false); y += p.scrollTop; }   // a scrolled sheet or modal
      if (p.inert || clipped(p, ps, p !== el)) return true;
      seen *= parseFloat(ps.opacity) || 0;                                        // see-through boxes inside each other add up
      if (!faint && seen < 0.1) faint = p;                                        // where it first gets see-through decides, alone
    }
    if (x <= 0 || y <= 0) return true;                                             // placed above or left of the page
    if (faint) return !fading(faint);
    return covered(el, r);
  }
"""

# Which box READ marked, asked again by every script that writes to it, presses it, attaches to it or reads it (#91): a page
# script may copy a mark onto another box after READ, or move it. READ stamps each box it marks with what the box is (sign);
# a box whose stamp no longer says what it is now is not the one READ saw. sees() is READ's sight rule for each kind of box: a
# file field is often hidden under the page's own button, a list or a radio needs only a box or a label; it needs _SEEN beside it.
# A file field with nothing a person can press to open it is the page's own tool: READ reports it as such (bare), never to attach to.
_SAME = r"""
  var SIGN = 'data-jobhelper-sign';
  function sign(el) { return [el.tagName, String(el.getAttribute('type') || '').toLowerCase(), el.getAttribute('name') || '', el.id || ''].join('|').slice(0, 400); }
  function same(el) { return !!el && el.getAttribute(SIGN) === sign(el); }
  // a file field a person can open: drawn itself, or with a label of its own, or something to press drawn around or beside it (a
  // button, a link, a box the keyboard reaches or with a click of its own, a label of no other field: a drop zone, an "Attach"
  // link), never past another file field.
  // shortcut: up to 5 parents out and 50 boxes per parent, so a big page stays quick; a button further out reads as none
  var OPENERS = 'button, [role=button], label, a, [tabindex], [onclick]';
  function opens(b, el) {
    return b.type !== 'submit' && b.type !== 'reset' && (b.tagName !== 'LABEL' || !b.control || b.control === el) && shown(b);
  }
  function reach(el) {
    if (shown(el) || Array.prototype.some.call(el.labels || [], shown)) return true;
    for (var node = el.parentElement, k = 0; node && k < 5; node = node.parentElement, k++) {
      if (node.querySelectorAll('input[type=file]').length > 1) return false;
      if (node.matches(OPENERS) && opens(node, el)) return true;
      var near = node.querySelectorAll(OPENERS);
      for (var i = 0; i < near.length && i < 50; i++) if (opens(near[i], el)) return true;
    }
    return false;
  }
  function sees(el) {
    try {
      var type = el.tagName === 'INPUT' ? String(el.getAttribute('type') || 'text').toLowerCase() : '';
      if (type === 'file') return reach(el);
      if (type === 'checkbox' || type === 'radio') return shown(el) || !!(el.labels && el.labels.length);
      return shown(el) && (el.tagName === 'SELECT' || !trap(el));
    } catch (e) { return false; }                 // a page that breaks the measuring: not known to be seen, so never used
  }
"""

# what a field is asked by more than its own label, for READ and REVIEW (each has its own `text`, `clean` and `label`)
_ASKED = r"""
  // the page's own functions, as a form's field named "matches" stands in front of the form's
  function is(el, what) { return Element.prototype.matches.call(el, what); }
  function first(el, what) { return Element.prototype.querySelector.call(el, what); }
  function all(el, what) { return Element.prototype.querySelectorAll.call(el, what); }
  function named(el) {                           // the name a page gives a part for screen readers
    var by = (el.getAttribute('aria-labelledby') || '').split(/\s+/), root = el.getRootNode();
    var said = by.map(function (id) { return id && root.getElementById ? text(root.getElementById(id)) : ''; }).filter(Boolean).join(' ');
    return clean(said || el.getAttribute('aria-label'));
  }
  // the headings a field stands under, from the nearest out: the legend or the name of its group, and the heading before it in
  // each part around it, with the higher ones it stands under ("Details" under "Criminal record"). Never the page's own title
  // (h1), which is often the name of the job.
  // shortcut: 10 parts out and 60 boxes back in each, so a big page stays quick; a heading further away reads as none
  function headings(el) {
    var found = [], H = 'h2, h3, h4, h5, h6, [role=heading]:not([aria-level="1"]):not(h1)';
    function level(h) { return Number(h.getAttribute('aria-level') || h.tagName.slice(1)) || 2; }
    for (var node = el, up = 0; node && up < 10 && found.length < __HEADINGS__; up++) {
      for (var b = node.previousElementSibling, back = 0, over = 9; b && back < 60 && over > 2; b = b.previousElementSibling, back++) {
        var h = is(b, H) ? b : (first(b, FIELD) ? null : first(b, H));      // a box around a heading, not the part of other fields
        if (h && level(h) < over && text(h) && text(h) === text(b)) { over = level(h); found.push(text(h).slice(0, __HEADING__)); }
      }
      node = node.parentElement || node.getRootNode().host;
      if (!node) break;
      var legend = node.tagName === 'FIELDSET' ? first(node, 'legend') : null;
      var own = legend && legend.closest('fieldset') === node ? text(legend) : (is(node, '[role=group], [role=radiogroup], [role=region], section, fieldset') ? named(node) : '');
      if (own) found.push(own.slice(0, __HEADING__));
    }
    return found.slice(0, __HEADINGS__);
  }
  function without(whole, parts) {
    parts.forEach(function (part) { if (part) whole = whole.replace(part, ' '); });
    return clean(whole);
  }
  var BESIDE = 160;                              // more words than this beside a field are not its label
  // all the words of a part or a text, where `text` and `label` cut them or drop them: only for the privacy rule
  function whole(what) {
    var said = typeof what === 'string' ? what : (what.nodeType === 3 ? what.data : what.innerText || what.textContent);
    said = String(said || '').replace(/\s+/g, ' ').trim();
    return said.length > __WHOLE__ ? said.slice(0, __WHOLE__ / 2 - 2) + ' \u2026 ' + said.slice(2 - __WHOLE__ / 2) : said;
  }
  // what a person fills in; typed rich text is an answer, never the words of a question
  var FIELD = 'input:not([type=hidden]), select, textarea, [contenteditable]:not([contenteditable=false]), [role=textbox]';
  var named_as = new Map(), texts = new Map();
  function alike(root, name) {
    if (!named_as.has(root)) {
      var by = new Map();
      Array.prototype.forEach.call(root.querySelectorAll('input[type=radio]'), function (r) { if (!by.has(r.name)) by.set(r.name, []); by.get(r.name).push(r); });
      named_as.set(root, by);
    }
    return named_as.get(root).get(name) || [];
  }
  // Two forms of one page can use one name for two questions: two or more buttons of a name in one form are a question of
  // their own. All others of that name are one question, also when the page puts each in a form or a part of its own.
  var counted = new Map();
  function owner(r, root) {                     // the form a radio button is asked in, null for the others
    if (!r.form) return null;
    if (!counted.has(root)) {
      var forms = new Map();
      Array.prototype.forEach.call(root.querySelectorAll('input[type=radio]'), function (b) {
        if (!b.form) return;
        if (!forms.has(b.form)) forms.set(b.form, Object.create(null));
        forms.get(b.form)[b.name] = (forms.get(b.form)[b.name] || 0) + 1;
      });
      counted.set(root, forms);
    }
    return counted.get(root).get(r.form)[r.name] > 1 ? r.form : null;
  }
  function choices(root, el) { return alike(root, el.name).filter(function (r) { return owner(r, root) === owner(el, root); }); }
  function of_form(groups, el, root) {          // what `groups` (a Map) keeps by name for the form of this radio button
    var form = owner(el, root);
    if (!groups.has(form)) groups.set(form, Object.create(null));
    return groups.get(form);
  }
  function says(r) { return r.labels && r.labels.length ? text(r.labels[0]) : ''; }
  // all the words around a group of choices, other fields' words too: only for the privacy rule, never the question itself
  function around(el, root) {
    var same = alike(root, el.name);
    if (!texts.has(same)) texts.set(same, [same.map(says).filter(Boolean), new Map()]);
    var said = texts.get(same)[0], cut = texts.get(same)[1];
    for (var node = el.parentElement, up = 0; node && up < 5; node = node.parentElement, up++) {
      if (!cut.has(node)) cut.set(node, without(text(node), said));
      var rest = cut.get(node);
      if (rest) return rest.length > __QUESTION__ ? '' : rest;
    }
    return '';
  }
  function line(node) { return node.nodeType === 3 ? clean(node.data) : text(node); }
  // what a person sees between the field before and a group of choices, the nearest first: from `node` up to `parts` parts
  // out, or (`first_part`) only from the nearest part that has any words
  function before(node, mine, parts, first_part) {
    var seen = [];
    for (var out = 0; node && out < parts && !(first_part && seen.some(line)); out++, node = node.parentElement) {
      for (var b = node.previousSibling; b; b = b.previousSibling) {
        if (b.nodeType === 3) { seen.push(b); continue; }
        if (b.nodeType !== 1 || mine.indexOf(b) >= 0 || mine.indexOf(b.control) >= 0) continue;
        if (is(b, FIELD) || first(b, FIELD) || b.control) return seen;
        // not a hidden line ("This field is required"). A part with no box of its own (display: contents) counts by the words
        // it shows, and never for the question: a script or a long text in it would be joined to it
        if (Element.prototype.getClientRects.call(b).length || !first_part && getComputedStyle(b).display === 'contents' && clean(b.innerText)) seen.push(b);
      }
    }
    return seen;
  }
  // the words in `node` that are not the field's own (a list's 250 countries are not its name); with `most` up to that many
  // characters and not cut, with `ahead` only those that stand before the field
  function beside(node, el, most, ahead) {
    var walker = el.ownerDocument.createTreeWalker(node, 4, null), out = '', t;
    while ((t = walker.nextNode()) && out.length < (most || 400)) {
      var p = t.parentElement;
      if (ahead && !el.contains(t) && (el.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING)) break;
      if (!p || el.contains(t) || /^(OPTION|OPTGROUP|SELECT|SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(p.tagName) || p.closest('button') || !p.getClientRects().length) continue;
      out += ' ' + t.nodeValue;
    }
    return most ? out : clean(out);
  }
  // the long names of a field, whole: its label, its name for screen readers, the legend of its choices, or with none of
  // these the words before it. A private word can stand behind the cut, and a long text beside a field is no label at all
  function spelled(el) {
    var FAR = 20 * __WHOLE__;                    // the most words of a part that are read: of a longer part the end is not seen
    var radio = el.type === 'radio', set = radio ? el.closest('fieldset') : null, root = el.getRootNode(), said = [];
    var of = radio ? el.closest('[role=radiogroup]') : el;                        // a radio button's own label is an answer
    function add(parts) {                        // together, as a name can be given in parts, then each alone
      parts = parts.filter(Boolean).map(function (part) { return whole(part.contains(el) ? beside(part, el, FAR) : part); });
      said.push(whole(parts.join(' ')));
      if (parts.length > 1) said.push.apply(said, parts);
    }
    if (set) add([first(set, 'legend')]);
    if (of) {
      add(Array.prototype.slice.call(of.labels || []));
      add((of.getAttribute('aria-labelledby') || '').split(/\s+/).map(function (id) { return id && root.getElementById ? root.getElementById(id) : null; }));
      said.push(whole(of.getAttribute('aria-label') || ''));
    }
    // with a short name already (a placeholder, "In a few words"), a long text counts only when it asks something: an
    // employer's words about itself over a box are not its question. Never as far as the whole page or its title
    var short_name = !!el.getAttribute('placeholder');
    for (var node = el.parentElement, up = 0; !radio && !said.some(Boolean) && node && up < 3; node = node.parentElement, up++) {
      if (is(node, 'main, body, [role=main]') || first(node, 'h1')) break;
      if (Array.prototype.some.call(all(node, FIELD), function (f) { return f !== el && !el.contains(f) && f.getClientRects().length; })) break;
      var words = whole(beside(node, el, FAR, true));
      if (words.length <= BESIDE) short_name = short_name || !!words;
      else if (!short_name || /[?\uFF1F\u061F]/.test(words)) said.push(words);
    }
    return said.filter(function (words) { return words.length > BESIDE; }).slice(0, __NAMES__);
  }
  // the lines above a group of choices, past a hint in their own box ("Choose one option"): only for the privacy rule too,
  // and of the long ones the nearest. They end at the page's own title (h1, often the name of the job)
  function above(el, root) {
    var found = [], longs = 0, mine = choices(root, el), TITLE = 'h1, [role=heading][aria-level="1"]';
    before(mine[0], alike(root, el.name), 15).some(function (b) {      // from the first choice, also when READ passes by it (disabled)
      if (b.nodeType === 1 && (is(b, TITLE) || first(b, TITLE))) return true;
      var words = whole(b);                      // long ones have a count of their own: they never push out a short line
      if (words && (words.length <= __QUESTION__ || ++longs <= __LONG__)) found.push(words);
      return found.length - Math.min(longs, __LONG__) >= __LINES__;
    });
    return found;
  }
  // `wide` is `around` where the group may be answered (READ): with no words in its reach the words found further off can be
  // a hint alone, so there is no question and the group is left to the person
  function question(el, root, wide) {      // what a group of choices is asked: its legend, its label, or the words around it
    var set = el.closest('fieldset');
    if (set && set.querySelector('legend') && text(set.querySelector('legend'))) return text(set.querySelector('legend'));
    var group = el.closest('[role=radiogroup]');
    if (group && label(group, root)) return label(group, root);
    var mine = choices(root, el), said = mine.map(says), node = el;
    for (var up = 0, inner = el; up < 5 && node.parentElement; up++) {
      inner = node;
      node = node.parentElement;
      if (Array.prototype.some.call(all(node, FIELD), function (f) { return mine.indexOf(f) < 0; })) break;      // these words belong to other fields too
      var rest = without(text(node), said);
      if (rest.length > __QUESTION__) break;
      if (rest) return rest;
    }
    // all the words between the field before and the choices: the nearest line alone can be a hint ("Choose one")
    // (one part further out when there are none: a box "Other" can stand between the choices)
    if (wide === '') return '';
    var near = clean(before(inner, mine, 5, true).reverse().map(line).join(' '));
    return near.length <= __QUESTION__ ? near : '';
  }
""".replace("__HEADINGS__", str(MAX_HEADINGS)).replace("__HEADING__", str(MAX_HEADING)).replace("__LINES__", str(MAX_LINES)).replace("__QUESTION__", str(MAX_QUESTION)) \
    .replace("__WHOLE__", str(MAX_WHOLE)).replace("__NAMES__", str(MAX_NAMES)).replace("__LONG__", str(MAX_LONG))

_READ = r"""
(function (host) {
  // another site is in front than the one asked for: nothing on it is marked
  if (host && String(location.hostname).replace(/^\[|\]$/g, '').toLowerCase() !== host) return JSON.stringify({moved: true, url: String(location.href).slice(0, 2000)});
  __CHOSEN__
  var MARK = 'data-jobhelper', OPT = 'data-jobhelper-opt', ADD = 'data-jobhelper-add', fields = [], frames = [], groups = new Map(), adds = [], n = 0, boxes = 0;
  function clean(t) { return String(t || '').replace(/\s+/g, ' ').trim().slice(0, 300); }
  function text(el) { return el ? clean(el.innerText || el.textContent) : ''; }
  __SEEN__
  __SAME__
  function stamp(el, attr, value) { el.setAttribute(attr, value); el.setAttribute(SIGN, sign(el)); }
  function byId(root, id) {
    try { return root.getElementById ? root.getElementById(id) : root.querySelector('#' + CSS.escape(id)); } catch (e) { return null; }
  }
  function label(el, root) {
    if (el.labels && el.labels.length && text(el.labels[0])) return text(el.labels[0]);
    var by = el.getAttribute('aria-labelledby');
    if (by) {
      var parts = by.split(/\s+/).map(function (id) { return text(byId(root, id)); }).filter(Boolean);
      if (parts.length) return clean(parts.join(' '));
    }
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
    var node = el;
    for (var i = 0; i < 3; i++) {
      node = node.parentElement;
      if (!node) break;
      if (others(node, el)) break;                // further out the words belong to other fields as well
      var around = beside(node, el);
      if (around.length > BESIDE) break;
      if (around) return around;
    }
    return '';
  }
  function beside_value(el) {                    // a list drawn around a text box shows its answer beside the box, not in it
    if (el.getAttribute('role') !== 'combobox' && !el.getAttribute('aria-autocomplete')) return false;
    var node = el;
    for (var up = 0; up < 4; up++) {
      node = node.parentElement;
      if (!node || others(node, el)) return false;
      var held = node.querySelector('[class*="single-value"], [class*="singleValue"], [class*="multi-value"], [class*="multiValue"]');
      if (held && text(held)) return true;
    }
    return false;
  }
  function others(node, el) {
    var all = node.querySelectorAll('input:not([type=hidden]), select, textarea');
    for (var i = 0; i < all.length; i++) if (all[i] !== el && !el.contains(all[i]) && all[i].getClientRects().length) return true;
    return false;
  }
  __ASKED__
  // what READ does not read this time (a frame out of sight, the rest of the page past the most fields): no mark a page planted
  // there, or an earlier READ left there, stays
  function strip(root, from) {
    var all = root.querySelectorAll('*');
    for (var i = from || 0; i < all.length; i++) {
      var el = all[i];
      [MARK, OPT, ADD, SIGN].forEach(function (attr) { el.removeAttribute(attr); });
      if (el.shadowRoot) strip(el.shadowRoot);
      if (el.tagName === 'IFRAME') { var inner = null; try { inner = el.contentDocument; } catch (e) { inner = null; } if (inner && inner.body) strip(inner); }
    }
  }
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length && fields.length < __MOST__; i++) {
      var el = all[i], tag = el.tagName;
      if (el.shadowRoot) walk(el.shadowRoot);
      if (tag === 'IFRAME') {
        var inner = null;
        try { inner = el.contentDocument; } catch (e) { inner = null; }
        if (inner && inner.body) { if (shown(el) && !trap(el)) walk(inner); else strip(inner); }      // a frame out of sight holds no field a person fills
        else if (el.src && shown(el)) frames.push(String(el.src).slice(0, 300));
        continue;
      }
      if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') {
        var role = el.getAttribute('role');
        el.removeAttribute(MARK);
        el.removeAttribute(ADD);
        el.removeAttribute(SIGN);
        if (!shown(el)) continue;
        if ((tag === 'BUTTON' || tag === 'A' || role === 'button') && el.type !== 'submit' && !el.disabled) {
          var says = text(el).slice(0, 80);       // "Add another job": noted, so that a row can be asked for
          if (/^\+?\s*add\b/i.test(says) && !/apply|submit|send|next|continue|save|finish|upload|file|attach/i.test(says)) {
            el.setAttribute(ADD, String(adds.length));
            adds.push({k: adds.length, text: says});
          }
        }
        if (role === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox') {      // a menu drawn by the page itself
          if (!sees(el)) continue;                // out of sight like a trap box: never opened
          var now = text(el);
          n++;
          stamp(el, MARK, String(n));
          fields.push({n: n, type: 'menu', name: '', id: clean(el.id).slice(0, 80), auto: '', label: label(el, root), spelled: spelled(el), hint: '', under: headings(el),
                       required: el.getAttribute('aria-required') === 'true', most: 0, options: [], combo: false,
                       filled: !!now && !/^(select|choose|please|pick|none|-|\u2014|\.)/i.test(now)});
        } else if (role === 'listbox' || role === 'radio' || role === 'checkbox' || role === 'switch') boxes++;
        continue;
      }
      el.removeAttribute(MARK);
      el.removeAttribute(OPT);
      el.removeAttribute(SIGN);
      var type = tag === 'INPUT' ? String(el.getAttribute('type') || 'text').toLowerCase() : tag.toLowerCase();
      if (type === 'hidden' || type === 'submit' || type === 'button' || type === 'reset' || type === 'image') continue;
      // A box the page keeps out of sight of screen readers is its own tool (a list's check that something was chosen), not a field.
      if (type !== 'file' && (el.getAttribute('aria-hidden') === 'true' || el.closest('[aria-hidden=true]'))) continue;
      if (type === 'checkbox' || type === 'radio') {
        if (!sees(el)) continue;
        if (type === 'checkbox' && !el.disabled) {
          var says = clean(el.labels && el.labels.length ? text(el.labels[0]) : (el.getAttribute('aria-label') || '')).slice(0, 120);
          if (/__TICK__/i.test(says) && !/__NEVER_TICK__/i.test(says)) {
            n++;
            stamp(el, MARK, String(n));
            fields.push({n: n, type: 'checkbox', name: clean(el.name).slice(0, 80), id: clean(el.id).slice(0, 80), auto: '', label: says, hint: '', under: headings(el),
                         required: false, filled: !!el.checked, most: 0, options: [], combo: false});
            continue;
          }
        }
        if (type === 'checkbox' || !el.name || el.disabled) { boxes++; continue; }
        var asked = of_form(groups, el, root), group = asked[el.name];              // the radio buttons of one question are one field
        if (!group) {
          n++;
          var wide = around(el, root);
          group = asked[el.name] = {n: n, type: 'radio', name: clean(el.name).slice(0, 80), id: '', auto: '', label: question(el, root, wide), around: wide, above: above(el, root), spelled: spelled(el),
                                     hint: '', under: headings(el), required: !!el.required, filled: false, most: 0, options: [], combo: false};
          fields.push(group);
        }
        stamp(el, OPT, group.n + ':' + group.options.length);
        group.options.push(clean(el.labels && el.labels.length ? text(el.labels[0]) : (el.getAttribute('aria-label') || el.value)).slice(0, 80));
        if (el.checked) group.filled = true;
        continue;
      }
      var bare = type === 'file' && !sees(el);    // a file field with nothing to open it by: reported, so the person is told, never attached to
      if (!bare && !sees(el)) continue;
      if (el.disabled || (el.readOnly && el.getAttribute('role') !== 'combobox')) continue;       // a list's box is often read-only: it is pressed, not typed in
      n++;
      stamp(el, MARK, String(n));
      var options = [];
      if (tag === 'SELECT') for (var k = 0; k < el.options.length && k < 300; k++) options.push(clean(el.options[k].text).slice(0, 80));
      var filled = false;
      if (type === 'file') filled = !!(el.files && el.files.length);
      else if (type !== 'password') filled = tag === 'SELECT' ? chosen(el) : (String(el.value || '').trim() !== '' || beside_value(el));
      var called = label(el, root), hint = clean(el.getAttribute('placeholder')).slice(0, 120);
      if (tag === 'SELECT' && !called && el.options.length && String(el.options[0].value) === '') hint = clean(el.options[0].text).slice(0, 120);   // "Select your country": all the name it has
      if (el.readOnly) type = 'menu';             // a box that cannot be typed in and opens a list: a menu like any other
      var part = '', group = '';                  // a date split into boxes ("MM" and "YYYY"): which part this is, and what the pair is called ("From")
      var asks = clean(el.getAttribute('aria-label') || hint || called).toLowerCase();
      if (tag === 'INPUT' && /^(mm|month|yyyy|year|dd|day)$/.test(asks)) {
        part = /^(mm|month)$/.test(asks) ? 'month' : (/^(yyyy|year)$/.test(asks) ? 'year' : 'day');
        var holder = el.parentElement ? (el.parentElement.closest('[role=group], fieldset') || el.parentElement) : null;
        var legend = holder && holder.tagName === 'FIELDSET' ? holder.querySelector('legend') : null;
        group = holder ? (legend && text(legend) ? text(legend) : label(holder, root)) : '';
      }
      var code = '';                              // a list of calling codes says which one it shows: the number beside it depends on it
      if (tag === 'SELECT' && filled && options.length >= 10 && options.filter(function (o) { return /\+\d{1,4}\b/.test(o); }).length > options.length * 0.7)
        code = (clean(el.options[el.selectedIndex].text).match(/\+\d{1,4}\b/) || [''])[0];
      fields.push({n: n, type: type, name: clean(el.name).slice(0, 80), id: clean(el.id).slice(0, 80),
                   auto: clean(el.getAttribute('autocomplete')).slice(0, 60), label: called, spelled: type === 'file' ? [] : spelled(el),
                   hint: hint, accept: type === 'file' ? clean(el.getAttribute('accept')).slice(0, 200) : '', bare: bare, code: code, part: part, group: group.slice(0, 120), under: headings(el),
                   required: !!(el.required || el.getAttribute('aria-required') === 'true'),
                   filled: filled, most: el.maxLength > 0 ? el.maxLength : 0, options: options,
                   combo: !el.readOnly && (el.getAttribute('role') === 'combobox' || !!el.getAttribute('aria-autocomplete') || el.getAttribute('aria-haspopup') === 'listbox')});
    }
    if (fields.length >= __MOST__) strip(root, i);
  }
  walk(document);
  return JSON.stringify({url: location.href, title: clean(document.title), from: String(document.referrer || '').slice(0, 2000), fields: fields, frames: frames.slice(0, 5), boxes: boxes, adds: adds.slice(0, 20)});
})(__HOST__)
""".replace("__MOST__", str(MAX_FIELDS)).replace("__CHOSEN__", _CHOSEN).replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).replace("__ASKED__", _ASKED.strip()) \
    .replace("__TICK__", CURRENT_BOX_WORDS + "|" + FLUENT_WORDS).replace("__NEVER_TICK__", NEVER_TICK_WORDS).strip()


def read_script(host: str) -> str:
    """The READ script for the form at this host: on a page of another host (or of none) it marks nothing and answers
    {moved, url}. An empty host checks nothing: that is READ."""
    return with_values(_READ, host=str(host or "").lower())


READ = read_script("")

FILL = r"""
(function (items, url, typed) {
  __CHOSEN__
  if (location.href !== url) return JSON.stringify({moved: true});
  var MARK = 'data-jobhelper', found = Object.create(null), done = [], skipped = [];
  __SEEN__
  __SAME__
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.shadowRoot) walk(el.shadowRoot);
      if (el.tagName === 'IFRAME') {
        var inner = null;
        try { inner = el.contentDocument; } catch (e) { inner = null; }
        if (inner && inner.body) walk(inner);
        continue;
      }
      var mark = el.getAttribute(MARK);
      if (mark) found[mark] = mark in found ? null : el;      // a mark on two boxes: the page copied it, neither is written
    }
  }
  // where typing goes now: the box in front, followed into components and into frames of the same site
  function focused() {
    var at = document.activeElement;
    for (var k = 0; at && k < 20; k++) {
      var inner = at.shadowRoot ? at.shadowRoot.activeElement : null;
      if (!inner && at.tagName === 'IFRAME') { try { inner = at.contentDocument ? at.contentDocument.activeElement : null; } catch (e) { inner = null; } }
      if (!inner) break;
      at = inner;
    }
    return at;
  }
  function tell(el, name) { el.dispatchEvent(new (el.ownerDocument.defaultView.Event)(name, {bubbles: true})); }
  function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim().toLowerCase(); }
  walk(document);
  items.forEach(function (item) {
    var el = found[String(item.n)];
    // the box READ marked, still what it was then and still where a person sees it
    if (!el || !same(el) || !sees(el) || el.disabled || el.readOnly) { skipped.push(item.n); return; }
    var view = el.ownerDocument.defaultView;
    if (el.tagName === 'SELECT') {
      if (chosen(el)) { skipped.push(item.n); return; }
      var want = norm(item.value), pick = -1;
      for (var k = 0; k < el.options.length; k++) {
        if (norm(el.options[k].text) === want || norm(el.options[k].value) === want) { pick = k; break; }
      }
      if (pick < 0) { skipped.push(item.n); return; }
      el.selectedIndex = pick;
    } else {
      if (String(el.value || '').trim() !== '') { skipped.push(item.n); return; }
      var proto = el.tagName === 'TEXTAREA' ? view.HTMLTextAreaElement.prototype : view.HTMLInputElement.prototype, put = false;
      if (typed) {              // the way typing arrives: some pages believe nothing else
        el.focus();
        // typing goes to the box in front: written that way only when it is this box (a page may pass the focus on to another)
        if (focused() === el) { try { put = el.ownerDocument.execCommand('insertText', false, item.value) && String(el.value || '') !== ''; } catch (e) { put = false; } }
        if (!put) {             // the page is not in front: the same events typing makes, made by hand
          Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, item.value);
          el.dispatchEvent(new view.InputEvent('input', {bubbles: true, inputType: 'insertText', data: item.value}));
          put = true;
        }
      } else Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, item.value);
    }
    if (!(typed && el.tagName !== 'SELECT')) tell(el, 'input');
    tell(el, 'change');
    el.style.outline = '2px solid ' + (item.check ? '#f59e0b' : '#22c55e');
    el.style.outlineOffset = '1px';
    done.push(item.n);
  });
  return JSON.stringify({done: done, skipped: skipped});
})(__ITEMS__, __URL__, __TYPED__)
""".replace("__CHOSEN__", _CHOSEN).replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).strip()

# A file goes to the page in pieces (a request to the browser has a size limit), then the pieces are made into the file the
# field is given, the way a file chosen by hand arrives. Only a file field that holds nothing is given one.
PUT = r"""
(function (key, part, url) { if (location.href !== url) return 'moved'; window[key] = (window[key] || '') + part; return String(window[key].length); })(__KEY__, __PART__, __URL__)
""".strip()

ATTACH = r"""
(function (n, key, name, kind, url) {
  var MARK = 'data-jobhelper', data = window[key] || '', found = null, twice = false;
  try { delete window[key]; } catch (e) { window[key] = ''; }
  if (location.href !== url) return JSON.stringify({moved: true});
  __SEEN__
  __SAME__
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.shadowRoot) walk(el.shadowRoot);
      if (el.tagName === 'IFRAME') {
        var inner = null;
        try { inner = el.contentDocument; } catch (e) { inner = null; }
        if (inner && inner.body) walk(inner);
        continue;
      }
      if (el.getAttribute(MARK) === String(n)) { twice = twice || !!found; found = el; }
    }
  }
  walk(document);
  // a mark on two boxes, or on a box that is not the one READ marked: the page copied or moved it
  if (twice || !same(found) || !sees(found) || found.tagName !== 'INPUT' || String(found.type).toLowerCase() !== 'file' || found.disabled) return JSON.stringify({ok: false, why: 'gone'});
  if (found.files && found.files.length) return JSON.stringify({ok: false, why: 'has'});
  try {
    var view = found.ownerDocument.defaultView, raw = atob(data), bytes = new view.Uint8Array(raw.length);
    for (var k = 0; k < raw.length; k++) bytes[k] = raw.charCodeAt(k);
    var box = new view.DataTransfer();
    box.items.add(new view.File([bytes], name, {type: kind, lastModified: Date.now()}));
    found.files = box.files;
  } catch (e) { return JSON.stringify({ok: false, why: 'refused'}); }
  found.dispatchEvent(new (found.ownerDocument.defaultView.Event)('input', {bubbles: true}));
  found.dispatchEvent(new (found.ownerDocument.defaultView.Event)('change', {bubbles: true}));
  var has = found.files && found.files.length === 1 ? found.files[0].size : -1;
  return JSON.stringify({ok: has >= 0, size: has});
})(__N__, __KEY__, __NAME__, __KIND__, __URL__)
""".replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).strip()

EMPTY = r"""
(function (wanted, url) {
  __CHOSEN__
  if (location.href !== url) return JSON.stringify({moved: true, empty: wanted});     // another page: nothing is known to be there
  var MARK = 'data-jobhelper', empty = [], found = Object.create(null);
  __SEEN__
  __SAME__
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.shadowRoot) walk(el.shadowRoot);
      if (el.tagName === 'IFRAME') { var inner = null; try { inner = el.contentDocument; } catch (e) { inner = null; } if (inner && inner.body) walk(inner); continue; }
      var mark = Number(el.getAttribute(MARK));
      if (!mark || wanted.indexOf(mark) < 0) continue;
      found[mark] = mark in found ? null : el;
    }
  }
  walk(document);
  for (var k = 0; k < wanted.length; k++) {
    // drawn anew by the page, or its mark copied onto a second box or moved to another one: not known to hold it
    var el = found[wanted[k]];
    if (!same(el) || (el.tagName === 'SELECT' ? !chosen(el) : String(el.value || '').trim() === '')) empty.push(wanted[k]);
  }
  return JSON.stringify({empty: empty});
})(__WANTED__, __URL__)
""".replace("__CHOSEN__", _CHOSEN).replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).strip()


CHOOSE = r"""
(function (action, n, arg, url) {
  if (location.href !== url) return JSON.stringify({moved: true});
  var MARK = 'data-jobhelper', OPT = 'data-jobhelper-opt', ADD = 'data-jobhelper-add', target = null, hits = 0, entries = [], numbered = [];
  var marked = Object.create(null), adders = Object.create(null);
  __SEEN__
  __SAME__
  function keep(map, key, el) { if (key) map[key] = key in map ? null : el; }      // a mark on two boxes: the page copied it, neither is pressed
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.shadowRoot) walk(el.shadowRoot);
      if (el.tagName === 'IFRAME') {
        var inner = null;
        try { inner = el.contentDocument; } catch (e) { inner = null; }
        if (inner && inner.body) walk(inner);
        continue;
      }
      if (el.getAttribute(MARK) === String(n)) { hits++; target = el; }
      keep(marked, el.getAttribute(OPT), el);
      keep(adders, el.getAttribute(ADD), el);
      if (/^m/.test(el.getAttribute(OPT) || '')) numbered.push(el);
      if (el.getAttribute('role') === 'option' && shown(el)) entries.push(el);
    }
  }
  // The only things ever pressed: what opens a menu, an entry of a menu, a radio button. Never a button that sends.
  function may(el) {
    if (!el || el.disabled || el.type === 'submit' || el.closest('[type=submit]')) return false;
    var role = el.getAttribute('role'), opens = role === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox' || !!el.getAttribute('aria-autocomplete');
    if (el.tagName === 'INPUT') return el.type === 'radio' || opens;
    return role === 'option' || opens;
  }
  function press(el) {
    var view = el.ownerDocument.defaultView;
    ['mousedown', 'mouseup', 'click'].forEach(function (name) {
      el.dispatchEvent(new view.MouseEvent(name, {bubbles: true, cancelable: true, view: view}));
    });
  }
  function mark(el) { el.style.outline = '2px solid #f59e0b'; el.style.outlineOffset = '1px'; }
  walk(document);
  // the box READ marked, still what it was then, else the page copied or moved the mark; first touched (opened) only where a
  // person sees it. An open menu may make the page under it take no click (pointer-events: none): it is still read, picked and closed.
  if (hits > 1 || (target && !same(target)) || (target && /^(open|tick)$/.test(action) && !sees(target))) target = null;
  if (action === 'add') {
    // A button that adds an empty row for another job or degree, and nothing else: its words are read again here.
    var more = adders[String(arg)], words = more ? String(more.innerText || more.textContent || '').replace(/\s+/g, ' ').trim() : '';
    if (!more || more.disabled || more.type === 'submit' || more.closest('[type=submit]') || !/^\+?\s*add\b/i.test(words)
        || /apply|submit|send|next|continue|save|finish|upload|file|attach/i.test(words)) return JSON.stringify({ok: false});
    press(more);
    return JSON.stringify({ok: true});
  }
  if (action === 'tick') {
    // One kind of tick box only: "I currently work here". Its words are read again here; a box that agrees to anything is refused.
    var box = target, label = box && box.labels && box.labels.length ? String(box.labels[0].innerText || box.labels[0].textContent || '') : (box ? String(box.getAttribute('aria-label') || '') : '');
    label = label.replace(/\s+/g, ' ').trim().slice(0, 120);       // read as READ reads it: one line, never a page of spaces
    if (!box || box.tagName !== 'INPUT' || box.type !== 'checkbox' || box.disabled
        || !/__TICK__/i.test(label) || /__NEVER_TICK__/i.test(label)) return JSON.stringify({ok: false});
    if (!box.checked) press(box);
    if (box.checked) mark(box.labels && box.labels.length ? box.labels[0] : box);
    return JSON.stringify({ok: box.checked});
  }
  if (action === 'radio') {
    var radio = marked[n + ':' + arg];
    if (!may(radio) || radio.type !== 'radio' || !same(radio) || !sees(radio)) return JSON.stringify({ok: false});
    if (!radio.checked) press(radio);
    if (radio.checked) mark(radio.labels && radio.labels.length ? radio.labels[0] : radio);
    return JSON.stringify({ok: radio.checked});
  }
  if (action === 'pick') {
    var entry = marked['m' + arg];
    if (!may(entry) || entry.getAttribute('role') !== 'option') return JSON.stringify({ok: false});
    press(entry);
    if (target) mark(target);
    return JSON.stringify({ok: true});
  }
  if (!may(target)) return JSON.stringify({ok: false});
  if (action === 'open') {
    if (target.tagName === 'INPUT') {
      target.focus();
      // A window that is not in front gets no word that the box was entered, and many lists open only on that word: it is said here.
      var seen = target.ownerDocument.defaultView;
      target.dispatchEvent(new seen.FocusEvent('focus', {bubbles: false}));
      target.dispatchEvent(new seen.FocusEvent('focusin', {bubbles: true}));
      press(target);
      if (arg) {
        var view = target.ownerDocument.defaultView;
        Object.getOwnPropertyDescriptor(view.HTMLInputElement.prototype, 'value').set.call(target, arg);
        target.dispatchEvent(new view.Event('input', {bubbles: true}));
      }
    } else press(target);
    return JSON.stringify({ok: true});
  }
  if (action === 'key') {                        // the other way a list opens: the arrow-down key, in the box that opens it
    var down = {key: 'ArrowDown', code: 'ArrowDown', keyCode: 40, which: 40, bubbles: true, cancelable: true}, win = target.ownerDocument.defaultView;
    target.dispatchEvent(new win.KeyboardEvent('keydown', down));
    target.dispatchEvent(new win.KeyboardEvent('keyup', down));
    return JSON.stringify({ok: true});
  }
  if (action === 'options') {
    var own = [], ids = String(target.getAttribute('aria-controls') || target.getAttribute('aria-owns') || '').split(/\s+/).filter(Boolean);
    ids.forEach(function (id) {
      var box = target.ownerDocument.getElementById(id);
      if (box) own = own.concat(Array.prototype.slice.call(box.querySelectorAll('[role=option]')).filter(shown));
    });
    var list = (own.length ? own : entries).slice(0, 300);
    numbered.forEach(function (el) { el.removeAttribute(OPT); });       // the entries of a list read before: one number, one entry
    list.forEach(function (el, k) { el.setAttribute(OPT, 'm' + k); });
    return JSON.stringify({options: list.map(function (el) { return String(el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 80); })});
  }
  if (action === 'close') {
    var view2 = target.ownerDocument.defaultView, key = {key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true, cancelable: true};
    target.dispatchEvent(new view2.KeyboardEvent('keydown', key));
    target.dispatchEvent(new view2.KeyboardEvent('keyup', key));
    if (target.tagName === 'INPUT' && String(target.value || '') !== '' && arg) {
      Object.getOwnPropertyDescriptor(view2.HTMLInputElement.prototype, 'value').set.call(target, '');
      target.dispatchEvent(new view2.Event('input', {bubbles: true}));
    }
    if (target.blur) target.blur();
    return JSON.stringify({ok: true});
  }
  return JSON.stringify({ok: false});
})(__ACTION__, __N__, __ARG__, __URL__)
""".replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).replace("__TICK__", CURRENT_BOX_WORDS + "|" + FLUENT_WORDS).replace("__NEVER_TICK__", NEVER_TICK_WORDS).strip()


def choose_script(action: str, n: int, arg: Any, url: str) -> str:
    """The CHOOSE script for one step with a menu or a radio button: "open" (arg: text to type, or ''),
    "options", "pick" (arg: the entry's number), "close" (arg: true to clear typed text), "radio" (arg: the button's number), "add" (arg: the number of a button
    that adds a row for another job or degree; n is not used)."""
    assert action in ("open", "key", "options", "pick", "close", "radio", "add", "tick")
    return with_values(CHOOSE, action=action, n=int(n), arg=arg, url=str(url))


def choose_answer(text: str) -> dict[str, Any]:
    data = page_reply(text)
    if data is None:
        return {"ok": False, "moved": False, "options": []}
    options = data.get("options") if isinstance(data.get("options"), list) else []
    return {"ok": bool(data.get("ok")), "moved": bool(data.get("moved")), "options": [" ".join(str(o).split())[:80] for o in options[:300]]}


VALUES = r"""
(function (wanted, url) {
  if (location.href !== url) return JSON.stringify({moved: true});
  var MARK = 'data-jobhelper', out = {}, found = Object.create(null);
  __SEEN__
  __SAME__
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.shadowRoot) walk(el.shadowRoot);
      if (el.tagName === 'IFRAME') {
        var inner = null;
        try { inner = el.contentDocument; } catch (e) { inner = null; }
        if (inner && inner.body) walk(inner);
        continue;
      }
      var mark = el.getAttribute(MARK);
      if (mark && wanted.indexOf(Number(mark)) >= 0) found[mark] = mark in found ? null : el;
    }
  }
  walk(document);
  for (var mark in found) {
    var el = found[mark];
    if (!same(el) || el.type === 'password' || el.type === 'file') continue;      // copied or moved by the page: left out
    if (el.tagName === 'SELECT') out[mark] = el.selectedIndex >= 0 ? String(el.options[el.selectedIndex].text).replace(/\s+/g, ' ').trim() : '';
    else if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') out[mark] = String(el.value || '').slice(0, 3000);
  }
  return JSON.stringify({values: out});
})(__WANTED__, __URL__)
""".replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).strip()

WATCH = r"""
(function () {
  __CHOSEN__
  var names = [], empty = 0;
  __SEEN__
  __SAME__
  function walk(root) {
    var all = root.querySelectorAll('input, textarea, select, iframe, *');
    for (var i = 0; i < all.length && names.length < 400; i++) {
      var el = all[i];
      if (el.shadowRoot) walk(el.shadowRoot);
      if (el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA' && el.tagName !== 'SELECT') continue;
      var type = String(el.getAttribute('type') || '').toLowerCase();
      if (type === 'hidden' || type === 'submit' || type === 'button' || type === 'password' || type === 'file' || type === 'checkbox' || type === 'radio') continue;
      if (!sees(el)) continue;                   // out of a person's sight, as READ counts it
      names.push(el.name || el.id || el.tagName);
      if (el.tagName === 'SELECT' ? !chosen(el) : String(el.value || '').trim() === '') empty++;
    }
  }
  walk(document);
  return JSON.stringify({url: location.href, fields: names.length, first: names.slice(0, 12).join('|').slice(0, 400), empty: empty});
})()
""".replace("__CHOSEN__", _CHOSEN).replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).strip()


REVIEW = r"""
(function () {
  __CHOSEN__
  var out = [], seen = new Map();
  __SEEN__
  __SAME__
  function clean(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
  function text(el) { return el ? clean(el.innerText || el.textContent) : ''; }
  __ASKED__
  function label(el) { return named(el) || name(el); }
  function name(el) {
    if (el.labels && el.labels.length && text(el.labels[0])) return text(el.labels[0]);
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
    var node = el;
    for (var i = 0; i < 3; i++) { node = node.parentElement; if (!node) break; var t = beside(node, el); if (t.length > BESIDE) break; if (t) return t; }
    return clean(el.getAttribute('placeholder') || el.name || el.id);
  }
  function walk(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length && out.length < 120; i++) {
      var el = all[i], tag = el.tagName;
      if (el.shadowRoot) walk(el.shadowRoot);
      if (tag === 'IFRAME') { var inner = null; try { inner = el.contentDocument; } catch (e) { inner = null; } if (inner && inner.body) walk(inner); continue; }
      if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') continue;
      var type = tag === 'INPUT' ? String(el.getAttribute('type') || 'text').toLowerCase() : tag.toLowerCase();
      if (type === 'hidden' || type === 'submit' || type === 'button' || type === 'reset' || type === 'image' || type === 'password' || type === 'file' || type === 'checkbox') continue;
      if (type === 'radio') {
        if (!el.name) continue;
        var asked = of_form(seen, el, root);
        if (!asked[el.name]) {
          asked[el.name] = {label: (question(el, root) || el.name).slice(0, 200), around: around(el, root), above: above(el, root), spelled: spelled(el), value: '', required: !!el.required, kind: 'radio', options: [],
                            name: String(el.name).slice(0, 100), id: '', hint: '', under: headings(el), auto: String(el.getAttribute('autocomplete') || '').slice(0, 100)};
          out.push(asked[el.name]);
        }
        var group = asked[el.name], says = el.labels && el.labels.length ? text(el.labels[0]) : clean(el.value);
        if (group.options.length < 300) group.options.push(says.slice(0, 80));     // "I agree" under "Your answer": consent
        if (el.checked) group.value = says.slice(0, 200);
        continue;
      }
      if (!sees(el)) continue;                   // out of a person's sight, as READ counts it
      var value = tag === 'SELECT' ? (chosen(el) ? clean(el.options[el.selectedIndex].text) : '') : String(el.value || '');
      var options = [];
      if (tag === 'SELECT') for (var k = 0; k < el.options.length && k < 300; k++) options.push(clean(el.options[k].text).slice(0, 80));
      out.push({label: name(el).slice(0, 200), spelled: spelled(el), value: value.slice(0, 3000), required: !!(el.required || el.getAttribute('aria-required') === 'true'), kind: type, options: options,
                name: String(el.name || '').slice(0, 100), id: String(el.id || '').slice(0, 100),
                hint: clean(el.getAttribute('placeholder') || el.getAttribute('aria-label') || '').slice(0, 200),
                under: headings(el), auto: String(el.getAttribute('autocomplete') || '').slice(0, 100)});
    }
  }
  walk(document);
  return JSON.stringify({url: location.href, title: clean(document.title).slice(0, 300), fields: out});
})()
""".replace("__CHOSEN__", _CHOSEN).replace("__SEEN__", _SEEN.strip()).replace("__SAME__", _SAME.strip()).replace("__ASKED__", _ASKED.strip()).strip()


def _texts(raw: dict[str, Any], key: str, most: int, longest: int) -> list[str]:
    """The list of texts a page script gave under `key` (the headings over a field, the lines above a group), checked."""
    found = raw.get(key)
    return [" ".join(str(text).split())[:longest] for text in found[:most]] if isinstance(found, list) else []


def _over(raw: dict[str, Any]) -> dict[str, list[str]]:
    """What the page scripts found over a field, checked (`headings`, `above` and `spelled` in `_ASKED`)."""
    above, longs = [], 0
    for line in _texts(raw, "above", MAX_LINES + MAX_LONG, MAX_WHOLE):
        longs += len(line) > MAX_QUESTION
        if len(line) <= MAX_QUESTION or longs <= MAX_LONG:
            above.append(line)
    return {"under": _texts(raw, "under", MAX_HEADINGS, MAX_HEADING), "above": above,
            "spelled": _texts(raw, "spelled", MAX_NAMES, MAX_WHOLE)}


def _asked_before(field: dict[str, Any], first: dict[str, dict[str, Any]]) -> None:
    """Let a group of radio buttons be judged by the words of the first group of its name too (`first`, by name): a page can
    put the buttons of one question in two forms, and the second part does not show the question. Like `above`, these
    words are never shown."""
    before = first.setdefault(str(field.get("name") or ""), field)
    if before is not field:
        field["above"] = [*field["above"], *filter(None, (before["label"], before["around"])), *before["above"]]
        field["under"] = [*field["under"], *before["under"]]
        field["spelled"] = [*field["spelled"], *before["spelled"]]
        if _private({"auto": before.get("auto")}):       # only then: "country" of one form says nothing of the next question
            field["auto"] = before["auto"]


def review_answer(text: str) -> dict[str, Any]:
    """What the REVIEW script gave back, checked. A field whose name marks it as personal or as payment, or whose
    value has the shape of a card number, an IBAN or a social security number (PrivateShape), keeps only whether it
    is filled in: its value goes no further. Consent is read as the planner reads it: a list or radios also by their
    options ("Your answer": "Yes" / "I agree")."""
    data = page_reply(text, FORM_REFUSED)
    if not isinstance(data.get("fields"), list):
        raise ValueError(FORM_REFUSED)
    fields: list[dict[str, Any]] = []
    first: dict[str, dict[str, Any]] = {}
    for raw in data["fields"][:120]:
        if not isinstance(raw, dict):
            continue
        label = " ".join(str(raw.get("label") or "").split())[:200]
        value = str(raw.get("value") or "")[:3000]
        kind = str(raw.get("kind") or "text")[:20]
        options = raw.get("options") if isinstance(raw.get("options"), list) else []
        named = {"label": label, "around": str(raw.get("around") or "")[:300], "name": raw.get("name"), "id": raw.get("id"), "hint": raw.get("hint"), "auto": raw.get("auto"),
                 **_over(raw),
                 "options": [str(o)[:80] for o in options[:300]]}
        if kind == "radio":
            _asked_before(named, first)
        nameless = not label and not str(raw.get("name") or "").strip() and not str(raw.get("id") or "").strip()
        # radio buttons also by their inner name alone: "sin" says more than "Which one?"
        asked = [named, {**named, "label": str(raw.get("name") or "")}] if kind == "radio" else [named]
        private = nameless or any(_private(one) or _consent(one, _picks_by_options(kind)) for one in asked) or PrivateShape(value).found
        fields.append({"label": label or "A field with no name", "value": "" if private else value, "filled": bool(value.strip()),
                       "required": bool(raw.get("required")), "private": private, "kind": kind})
    return {"url": str(data.get("url") or ""), "title": str(data.get("title") or "")[:300], "fields": fields}


PAGE = r"""
(function () {
  function clean(t) { return String(t || '').replace(/[ \t\u00a0]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim(); }
  var main = document.querySelector('main, article, [role=main]') || document.body;
  var text = clean(main ? main.innerText : '');
  if (text.length < 400 && document.body) text = clean(document.body.innerText);
  // Most job pages also state the job in a form meant for search engines: read there, nothing has to be guessed.
  var stated = null, blocks = document.querySelectorAll('script[type="application/ld+json"]');
  function one(v) { return Array.isArray(v) ? v[0] : v; }
  function find(node) {
    if (!node || typeof node !== 'object' || stated) return;
    if (Array.isArray(node)) { node.forEach(find); return; }
    var kind = node['@type'];
    if (kind === 'JobPosting' || (Array.isArray(kind) && kind.indexOf('JobPosting') >= 0)) {
      var org = one(node.hiringOrganization) || {}, place = one(node.jobLocation) || {}, addr = one(place.address) || {};
      stated = {title: clean(node.title).slice(0, 160), company: clean(typeof org === 'string' ? org : org.name).slice(0, 120),
                location: clean([addr.addressLocality, addr.addressCountry && (addr.addressCountry.name || addr.addressCountry)].filter(function (x) { return typeof x === 'string' && x; }).join(', ')).slice(0, 120)};
      return;
    }
    if (node['@graph']) find(node['@graph']);
  }
  for (var i = 0; i < blocks.length && !stated; i++) { try { find(JSON.parse(blocks[i].textContent)); } catch (e) {} }
  return JSON.stringify({url: location.href, title: clean(document.title).slice(0, 300), text: text.slice(0, 12000), stated: stated});
})()
""".strip()


def page_answer(text: str) -> dict[str, str]:
    """What the PAGE script gave back: the address, the title and the words of the page, as plain text."""
    data = page_reply(text, "The page did not answer. Reload it and ask me again.")
    stated = data.get("stated") if isinstance(data.get("stated"), dict) else {}
    return {"url": str(data.get("url") or "")[:2000], "title": " ".join(str(data.get("title") or "").split())[:300],
            "text": str(data.get("text") or "")[:12000],
            "stated": {key: " ".join(str(stated.get(key) or "").split())[:160] for key in ("title", "company", "location")}}


def values_script(numbers: list[int], url: str) -> str:
    """The VALUES script: what the fields with these numbers hold now. Asked only for fields the assistant itself filled in."""
    return with_values(VALUES, wanted=[int(n) for n in numbers], url=str(url))


def values_answer(text: str) -> dict[int, str]:
    data = page_reply(text) or {}
    values = data.get("values")
    return {int(k): str(v)[:3000] for k, v in values.items() if str(k).isdigit()} if isinstance(values, dict) else {}


def watch_answer(text: str) -> dict[str, Any]:
    """Where the form stands: {url, sign, empty}. `sign` changes when the page shows other fields."""
    data = page_reply(text)
    if data is None:
        return {"url": "", "sign": "", "empty": 0}
    count = data.get("fields") if isinstance(data.get("fields"), int) else 0
    return {"url": str(data.get("url") or "")[:500], "sign": f"{count}:{str(data.get('first') or '')[:400]}",
            "empty": data.get("empty") if isinstance(data.get("empty"), int) else 0}


def fill_script(items: list[dict[str, Any]], url: str, typed: bool = False) -> str:
    """The FILL script for these values. They travel as data (JSON), never as code. `typed` writes them the
    way typing arrives, for a page that threw away what was written the plain way."""
    data = [{"n": int(i["n"]), "value": str(i["value"]), "check": bool(i.get("check"))} for i in items]
    return with_values(FILL, items=data, url=str(url), typed=bool(typed))


PIECE = 150_000                 # characters of a file sent to the page in one request
MAX_FILE = 4 * 1024 * 1024      # a larger file is left to the person
FILE_TYPES = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              ".doc": "application/msword", ".txt": "text/plain", ".rtf": "application/rtf", ".odt": "application/vnd.oasis.opendocument.text"}


def put_scripts(key: str, content: bytes, url: str) -> list[str]:
    """The PUT scripts that carry a file to the page, piece by piece (as text; it is data, never code). A tab in front
    that is no longer the form at `url` gets nothing and answers "moved"."""
    import base64
    text = base64.b64encode(content).decode("ascii")
    return [with_values(PUT, key=str(key), part=text[i:i + PIECE], url=str(url)) for i in range(0, len(text), PIECE)]



def attach_script(n: int, key: str, name: str, url: str) -> str:
    """The ATTACH script: give the file field with this number the file that was carried over under `key`."""
    kind = FILE_TYPES.get(os.path.splitext(str(name))[1].lower(), "application/octet-stream")
    return with_values(ATTACH, n=int(n), key=str(key), name=str(name), kind=kind, url=str(url))


def attach_answer(text: str) -> dict[str, Any]:
    data = page_reply(text)
    if data is None:
        return {"ok": False, "moved": False, "why": "refused", "size": -1}
    return {"ok": data.get("ok") is True, "moved": data.get("moved") is True, "why": str(data.get("why") or ""),
            "size": data.get("size") if isinstance(data.get("size"), int) else -1}


def takes(accept: str, name: str) -> bool:
    """Whether a file field that says it accepts `accept` (".pdf,.docx", "application/pdf", "image/*") takes this file.
    A field that says nothing takes anything."""
    wanted = [w.strip().lower() for w in str(accept or "").split(",") if w.strip()]
    if not wanted:
        return True
    ending = os.path.splitext(str(name))[1].lower()
    kind = FILE_TYPES.get(ending, "")
    return any(w == ending or w == kind or (w.endswith("/*") and kind.startswith(w[:-1])) or w == "*/*" for w in wanted)


_FILE_CV = re.compile(r"resum|\bcv\b|curriculum|vitae|životopis|zivotopis|lebenslauf")
_FILE_LETTER = re.compile(r"cover|motivation|motivační|motivacni|průvodní|pruvodni|\bletter\b|anschreiben")
_FILE_OTHER = re.compile(r"other|additional|further|supporting|attachment|document|certificate|příloh|priloh")
_FILE_NOT = re.compile(r"photo|picture|avatar|portrait|passport|\bid\b|identity|visa|permit|transcript|portfolio|video|signature")


def file_kind(field: dict[str, Any]) -> str:
    """Which file a file field asks for: "cv", "letter", "other" (a place for further documents), or '' when it is not said
    or it is something only you have (a photo, a passport, a transcript)."""
    words = _words(field)
    if _FILE_NOT.search(words):
        return ""
    if _FILE_CV.search(words):
        return "cv"
    if _FILE_LETTER.search(words):
        return "letter"
    return "other" if _FILE_OTHER.search(words) else ""


def empty_script(numbers: list[int], url: str) -> str:
    """The EMPTY script: which of these fields hold nothing now. It says only that, never what a field holds."""
    return with_values(EMPTY, wanted=[int(n) for n in numbers], url=str(url))


def empty_answer(text: str, wanted=()) -> list[int]:
    """The fields the look after a fill found empty; on another page, every field it was asked about (`wanted`)."""
    data = page_reply(text) or {}
    empty = data.get("empty")
    if data.get("moved") or not isinstance(empty, list):
        return sorted(set(wanted))                  # another page, or no readable answer: none is known to hold its value
    return [n for n in empty if isinstance(n, int)]


# ── what a field is ─────────────────────────────────────────────────────────
PASSWORD = "A password is yours to type."
FILE = "I cannot tell which of your files this field wants. Attach it yourself."
FILE_BUTTON = "This page takes files only through its own buttons, so I cannot attach them. Press its button and choose each file yourself."
FILE_NO_JOB = "Choose the job this form is for, and I will attach its CV and its letter."
FILE_NO_CV = "I found no CV file to attach. Attach it yourself."
FILE_NO_LETTER = "There is no letter file for this job. Attach your own."
FILE_OTHER = "The letter has a field of its own on this form. Further documents (certificates, diplomas) are yours to add."
FILE_FORMAT = "The field takes {accept}; the file I have is {name}. Attach it yourself."
FILE_BIG = "The file {name} is larger than 4 MB. Attach it yourself."
FILE_REFUSED = "The page did not take the file. Attach it yourself."
FILE_CHECK = "Look that the page shows the file."
FILE_MASTER = "This is your own CV, not one adapted to this job. " + FILE_CHECK
FILE_REASONS = (FILE, FILE_BUTTON, FILE_NO_JOB, FILE_NO_CV, FILE_NO_LETTER, FILE_OTHER, FILE_BIG, FILE_REFUSED)
PRIVATE = "Personal or payment information: fill it in yourself."
CHOICE = "Choose it yourself."
CONSENT = "It gives consent in your name: answer it yourself."
DATE = "Pick the date yourself."
UNKNOWN = "I did not recognise this field."
NO_DETAIL = "Not in My details yet: add your {what} there and ask me again."
NO_CURRENT_JOB = "None of your jobs in My details goes on now. Mark the job you have now there, or fill this in yourself."
TOO_LONG = "The field takes {most} characters and this is {size}. Shorten it and paste it yourself."
NO_COUNTRY = "The list has no entry for {country}. Choose it yourself."
NO_JOB = "An open question: choose the job this form is for, and I will draft the answer from your CV."
NO_LETTER = "No letter written by the app for this job. Paste your own."
TOO_MANY = f"More than {form_answers.MAX_QUESTIONS} open questions: ask me again after these are done."

# "Número de", "Nº", "N° de votre", "num" before what is numbered, in Spanish and French without accents. "Nº" reads as
# "No", so it needs a space after it ("no iva", not "Niva"). The account rule in `_PRIVATE` ("N° de compte") spells its own
# prefix: it also counts inside a joined word ("minumerodecuenta") and must not read "No cuenta con …" as a number
_NUMERO = r"(?:(?:numeros?|num|nro|n ?°) ?|n ?o? )(?:(?:del?|du|d.) ?)?(?:(?:la|su|tu|votre) ?)?"
_PRIVATE = re.compile(r"passw|captcha|card ?number|credit card|\biban\b|\bbank|account number|social security|\bssn\b"
                      r"|signature|sign electronically|\bsign (?:here|below)\b|\bsigned\b|(?:name|initials) to confirm|signatory|initials"
                      r"|to certify|to agree|i declare|\bconfirm (?:that|you)\b"
                      # a card or a code named by the page only ("cc_number", "card_no", "mfa_code")
                      r"|\bcc ?(?:num|number|exp|csc|cvc|cvv)|\bcard ?(?:num|no)\b|\bbday\b|\b(?:pw|mfa|2fa|totp)\b|auth(?:entication)? code"
                      r"|\bcv[cv]2?\b|\bccv\b|\bcv2\b"
                      r"|national id|id number|passport|birth|\bdob\b|\bage\b|gender|\bsex\b|pronoun|\brace\b|ethnic|disab|veteran"
                      r"|religio|orientation|marital|criminal|convict|health"
                      # #84: more of the same, and codes that sign you in
                      r"|born on|year (?:of )?birth|year born|maiden name|\bpin\b|\bpwd\b|one.?time (?:code|password)"
                      r"|verification code|\botp\b|sort code|routing (?:number|no\b)|swift ?(?:code|bic)|\bbic (?:code|number)"
                      r"|social insurance|insurance number"
                      r"|\bpesel\b|licen[cs]e (?:number|no\b)|passcode|\d-digit code|code (?:we|that we) sent|enter the code"
                      r"|account (?:no\b|number)|\bni (?:number|no\b)|diagnos(?:is|es|ed)\b|medication|union membership"
                      r"|medical (?:conditions?|history|records?|needs?|issues?|certificate)|allerg|pregnan"
                      r"|political (?:views?|opinions?|affiliation|party|beliefs?)|trade union"
                      # the card's own name and date, citizenship and tax; the same in Czech and German (audit before 1.2.0)
                      r"|name on (?:the )?card|card ?holder|expir(?:y|ation)? ?(?:date|month|year)|valid (?:thru|through|until)"
                      r"|citizenship|nationality"
                      r"|\btax ?(?:id|number|no\b|code|identif)|tax ?payer|\bvat ?(?:id|number|no\b)|\bust.?id"   # not "before tax"
                      r"|security code|\bexp\.? ?date\b"
                      r"|narozen|pohlav|p[řr][íi]slu[šs]nost|rodn[ée] [čc][íi]slo|ob[čc]ansk|ob[čc]anstv|n[áa]rodnost|\bv[ěe]k\b"
                      r"|da[ňn]ov[ée] identifika|\bdi[čc]\b|rodinn[ýy] stav|[čc][íi]slo (?:karty|[úu][čc]tu|op\b|pasu|pas\b)|platnost karty"
                      r"|geburt|geboren|geschlecht|staatsangeh|staatsb(?:[üu]|ue)rger|nationalit|steuer(?:liche)? ?(?:nummer|nr\b|-?id|ident)"
                      r"|ausweis|reisepass|sozialversicherung|rentenversicherung|\bsv ?nummer|kreditkart|kartennummer|karteninhaber"
                      r"|ablaufdatum|kontonummer|\bkonto ?nr\b|\balter\b|familienstand|national insurance"
                      # #89: a secret by its own noun; the same in Czech and German ("Heslo", "Číslo platební karty",
                      # "Kartenprüfnummer"); a key, a code, a token or a card: see _PRIVATE_WHOLE
                      r"|passphrase|kennw[oö]rt|\bhesl(?:o|a|em)\b|\bacct\b"
                      r"|\b(?:platebn|kreditn|debetn|bankovn)[íi] kart|karten ?(?:nummer|nr\b|pr(?:ü|ue)f|inhaber|daten)"
                      r"|(?:bank|debit|giro|\bec|zahlungs) ?karte|blood (?:type|group)|krevn[íi] skupin|blutgruppe"
                      # the same in Polish ("Hasło"); the other Polish and Slovak names are the last block
                      r"|\bhas[łl](?:o|a|em)\b"
                      # #145: the question and answer that open an account, by any of their names ("Security question",
                      # "Secret answer", "Memorable word"), not "Security questionnaire"; the same in Spanish and French
                      r"|\b(?:secret|security|memorable) (?:questions?|answers?|words?|phrases?)\b|memorable information"
                      r"|\b(?:pregunta|respuesta) (?:de seguridad|secreta)|\b(?:question|r[ée]ponse) (?:de s[ée]curit[ée]|secr[èe]te)"
                      # #145: a password and a card in Spanish and French, also without the accent ("Contraseña", "Contrasena",
                      # "Mot de passe", "Número de tarjeta", "Titulaire de la carte"), not "Palabras clave" or "Passe-temps"
                      r"|contrase[ñn]a|\bclave (?:de acceso|secreta)\b|\bmots? de passe\b|\bcode (?:secret|confidentiel)\b"
                      r"|\bn[úu]mero de (?:la )?tarjeta|\bnum[ée]ro de (?:la )?carte\b|titular de la tarjeta|titulaire de la carte"
                      r"|\btarjeta de (?:cr[ée]dito|d[ée]bito)|\bcarte (?:bancaire|de cr[ée]dit|de d[ée]bit)|c[óo]digo de seguridad|cryptogramme"
                      # the card's code, the bank account, the birth and the maiden name in French and Spanish, by the noun of
                      # the thing, also as an inner name ("compteBancaire", "fechanacimiento"). Without accents: a reading
                      # with none is always asked too (`PrivacyReading.latin_readings`). "bancaire" counts only after what is
                      # yours, not in "Expérience bancaire"; "naissance" not in "Connaissances" or "Renaissance"
                      r"|\b(?:code|numero) ?(?:de ?)?securite\b|\bcode de ?verification\b|\bcodigo ?(?:de ?)?(?:seguridad|verificacion)\b"
                      r"|\bcode (?:de )?(?:la |votre )?carte\b|\bcodigo (?:de )?(?:la |su |tu )?tarjeta\b"
                      r"|\bcode a \d chiffres|\bcodigo de \d (?:digitos|cifras)|\b(?:dos|dorso|reverso) de (?:la|votre|su|tu) (?:carte|tarjeta)\b"
                      r"|(?:comptes?|cartes?|coordonnees|donnees|informations?|references?|identites?|domiciliation|code) ?bancaires?\b"
                      r"|(?:cuentas?|tarjetas?|datos|informacion|coordenadas|detalles|referencias?|clave) ?bancari[ao]s?\b"
                      # "N° de compte", "Nº de cuenta"; not a report ("compte rendu"), "No cuenta con …" or "Número de cuentas"
                      r"|(?:numeros?|\bnum|\bnro|\bn ?°|\bn ?o(?= d[eu] )) ?(?:d[eu] ?)?(?:(?:la|votre|su|tu) )?(?:comptes?\b(?! ?rendu)|cuenta\b)"
                      r"|\b(?:compte|cuenta) (?:numero\b|n ?°)|\btitulaire du compte\b|\btitular de la cuenta\b|\brib\b|\bclabe\b"
                      r"|\bcomptes? (?:en banque|courants?|(?:d.)?epargne)\b|\bcuentas? (?:corrientes?|de ahorros?|en (?:el |un )?banco|del banco)\b"
                      r"|\b(?:code|nom de (?:la|votre)) banque\b|\bcode guichet\b|\bnombre del banco\b"
                      r"|(?<!con)(?<!re)naissance|(?<!re)nacimiento|\bdate ?(?:de )?naiss\b|\b(?:fecha|fec|f) (?:de )?nac\b|cumpleanos"
                      r"|\bné(?:[ ·/]?e)? (?:le|à|en)\b|\bne ?e le\b|\bnacid[oa](?:[ /]?a)? (?:el|en)\b"
                      r"|\bnom ?(?:de ?)?jeune ?fille\b|\b(?:apellidos?|nombre) ?(?:de ?)?solter[ao]\b"
                      # the same kinds in Polish and Slovak, by the noun of the thing, also as a joined inner name
                      # ("dataurodzenia", "cislouctu"). Without accents, as above; only the Polish "ł" has no accent to take
                      # out, so "[lł]". The case of the word tells yours from a line of work: "Karta płatnicza", not
                      # "Doświadczenie z kartami płatniczymi"; "Niepełnosprawność", not "Praca z osobami niepełnosprawnymi".
                      # Left out: public company numbers (REGON, KRS, IČO), a driving licence without its number, and what is
                      # private only as a whole part ("NIP", "Data ważności": see _PRIVATE_WHOLE)
                      # first what also counts inside a joined word; then whole words, one "\b" for all of them (faster)
                      r"|urodzeni|narodeni[ae]\b|obywatelstw|obcianstv|niepe[lł]nosprawn(?:osci?|[ya])\b|paszport(?:u|owe)?\b"
                      # birth, age, sex, nationality, marital status ("Urodzony w", not "Urodziny firmy")
                      r"|\b(?:(?:data|miejsce) ?(?:urodzin|ur)|(?:datum|miesto) ?(?:narodenin|nar)"
                      r"|(?:urodzon|naroden)[ya](?: ?/ ?-?a)? (?:dnia|dna|w|v)"
                      r"|wiek|p[lł](?:ec|ci)|narodowosci?|stan ?cywilny|rodinnystav"
                      # health ("Zdravotný stav", not "Zdravotná sestra"); "ZTP" without its accent is also a network term
                      r"|osoba z niepe[lł]nosprawnoscia|inwalidztw[oa]|stan(?:ie)? ?zdrowia"
                      r"|(?:informacje|dane) o zdrowiu|grupa ?krwi|krvna ?skupina|postihnuti[ea]|zdravotne ?postihnut[ya]"
                      r"|zdravotn(?:y|e|eho) ?(?:stavu?|znevyhodneni[ea]|obmedzeni[ea])"
                      r"|osoba so zdravotnym (?:postihnutim|znevyhodnenim)|invalidit[aeu]|stupen invalidity"
                      r"|invalidn(?:y|eho) dochod(?:ok|ku)|zťp|(?:preukazu?|so) ztp"
                      # an identity card, a passport, a national, insurance or licence number; not another proof or
                      # document ("Numer dowodu zakupu", "Občianske združenie")
                      r"|dowodu? ?osobist(?:y|ego)|(?:dokument|dowod)u? ?tozsamosci|seria i (?:numer|nr) dokumentu"
                      r"|(?:numer|nr|seria) ?dowodu(?! (?:zakupu|wp[lł]aty|dostawy|nadania|ksiegow|rejestrac))"
                      r"|(?:numer|nr) ?(?:pesel|ubezpieczenia|prawa ?jazdy)"
                      r"|obciansk(?:y|eho) ?preukazu?|(?:doklad|preukaz)u? ?totoznosti|cestovn(?:y|eho) ?pasu?"
                      r"|č\.? ?op|cislo ?(?:vodicskeho ?preukazu|poistenca|(?:socialneho|zdravotneho) ?poistenia)"
                      # the birth number, name, town and certificate in Slovak, and the maiden name
                      r"|rodn(?:e|y|eho) ?(?:cisl[oa]|c|priezvisk[oa]|men[oa]|mest[oa]|listu?)|za ?slobodna"
                      r"|dievcenske(?:ho)? ?(?:priezvisk[oa]|men[oa])|nazwisko ?(?:panienskie|rodowe)|(?:panienskie|rodowe) ?nazwisko"
                      # tax, the bank account, the card and its codes ("Imię i nazwisko na karcie", "Kod bezpieczeństwa"),
                      # and the question that opens an account
                      r"|(?:numer|nr) ?(?:nip|vat|podatkowy|konta|rachunku|karty)|identyfikacji ?podatkowej|ic ?dph"
                      r"|(?:w[lł]asciciel|posiadacz) ?(?:konta|rachunku|karty)|(?:majitel|vlastnik|drzitel) ?(?:uctu|karty)"
                      r"|(?:cisl[oa]|c\.?) ?(?:uctu|karty|pasu)|cisloop"
                      r"|kart[aye] ?(?:p[lł]atnicz|kredytow|debetow)(?:a|ej)|(?:platobn|kreditn|debetn)(?:a|ej|u) ?kart[ayu]"
                      r"|(?:numer|imie|nazwisko) na karcie|(?:cislo|meno|priezvisko) na karte|dane ?karty|udaje (?:karty|o karte)"
                      r"|(?:waznosc|platnost)i? ?karty|kod ?(?:bezpieczenstwa|zabezpieczajacy|weryfikacyjny|autoryzacyjny)"
                      r"|kod (?:z )?sms|sms ?kod|(?:bezpecnostny|overovaci|autorizacny) ?kod"
                      r"|pytanie bezpieczenstwa|bezpecnostn(?:a|u) otazk[au])\b"
                      # the same kinds in Spanish, French, Czech and German: what the rules above leave open. Without accents, as
                      # above; a German "ü" or "ä" is also written "ue" or "ae". The words before it, the plural or the case tell yours
                      # from a line of work: "Grado de la discapacidad", not "Personas con discapacidad" or "Atención a la discapacidad";
                      # "Behinderung", not "Menschen mit Behinderung"; "Zdravotní postižení", not "Osoby se zdravotním postižením".
                      # Left out: a driving licence without its number, public company numbers (SIRET, IČO), a health insurer, and
                      # what is private only as a whole part ("Genre", "DNI", "Gültig bis": see _PRIVATE_WHOLE)
                      # first what also counts inside a joined word; then whole words, one "\b" for each language
                      r"|(?<!inter)nacionalidad\b|(?:pasaporte|passeport)\b|minusvalia\b"
                      r"|(?<!\ba la )(?:ciudadania|citoyennete|(?<!s con )discapacidad)\b"
                      # Spanish and French: a number of yours, then the thing it is the number of
                      r"|\b" + _NUMERO + r"(?:dni|nie|nif|(?:nu?)?ss|s s|rfc|cni|nir|insee|[it]va|fiscal|carte|tarjeta|cedula|identi(?:dad|te)"
                      r"|seg(?:uridad)? ?social|afiliacion|secu(?:rite ?sociale)?|assure|assurance ?maladie"
                      r"|identificacion ?(?:personal|nacional)|(?:permiso|carnet?|licencia) ?(?:de ?)?(?:conducir|conduccion|manejo|residencia)"
                      r"|permis ?(?:de ?)?conduire)\b|\bcondu(?:cir|ire) ?numero\b"
                      # Spanish: birth, age, sex, marital status
                      r"|\b(?:fec(?:ha)? ?(?:de ?)?nac(?:im)?|(?:cuando|donde) naci(?:o|ste)|(?<!tercera )edad|sexo"
                      r"|identidad ?(?:de ?)?genero|genero del? (?:la )?candidat[oa]|estado ?civil|situacion ?(?:familiar|conyugal)"
                      r"|(?:(?:apellidos?|nombre) ?(?:de ?)?|estas? )casad[oa]"
                      # an identity card ("dni" alone is also "days" in Polish, Czech and Slovak) and tax
                      r"|(?:documento|carnet?|cedula|tarjeta) ?(?:nacional ?)?(?:de ?)?identi(?:dad|ficacion)|(?:del?|el|su|tu) dni|dni del?"
                      r"|(?:dni|nie|nif|cif)(?: ?/ ?| [oy] )?(?:dni|nie|nif)|nif ?/ ?cif|tarjeta ?(?:de ?residencia|sanitaria)"
                      r"|identificacion ?(?:fiscal|tributaria|oficial)|curp|homoclave|cui[lt]"
                      # health
                      r"|(?:discapacitad|minusvalid)[oa]|estado ?(?:de ?)?salud|problemas? de salud|condicion de salud"
                      r"|condicion(?:es)? medicas?|(?:historial|certificado) medico|(?:alguna enfermedad|enfermedad cronica)|padeces?"
                      r"|grupo ?sanguineo|tipo de sangre|embaraz(?:o|ada)|invalidez|incapacidad permanente"
                      # the account, the card and the codes
                      r"|titular ?(?:tarjeta|cuenta)|datos de (?:la |su |tu )?tarjeta"
                      r"|(?:caducidad|vencimiento|validez) ?(?:de )?(?:(?:la|su|tu) )?tarjeta"
                      r"|(?:nombre|aparece|figura) ?(?:en )?(?:(?:la|su|tu) )?tarjeta"
                      r"|codigo ?(?:de ?)?(?:acceso|confirmacion|activacion|autenticacion|autorizacion|un solo uso)"
                      r"|codigo ?(?:recibido )?(?:por )?sms|clave ?(?:de ?)?(?:acceso|usuario|personal)"
                      r"|(?:nueva|repit[ae]|repetir|confirm(?:e|a|ar)) (?:(?:la|su|tu) )?clave)\b"
                      # French: birth, sex, marital status ("État civil", not "Agent d'état civil")
                      r"|\b(?:etes vous nee?|sexe|identite ?(?:de ?)?genre|genre (?:du|de la) candidate?|(?<!d['’])etat ?civil"
                      r"|(?:situation|statut) ?(?:de ?)?(?:famille|familiale?|matrimoniale?|conjugale?)|vous mariee?|nom ?(?:d.? ?)?epouse"
                      # an identity card, a residence card and tax
                      r"|(?:carte|pieces?|papiers|document|justificatif|titre) ?(?:nationale ?)?(?:d.? ?)?identite"
                      r"|(?:titre|carte) ?(?:de ?)?sejour|carte de resident|carte ?vitale|identi(?:fication|fiant) ?fiscale?"
                      # health ("Êtes-vous en situation de handicap ?", not "Enfants en situation de handicap" or "Le secteur du handicap")
                      r"|(?<!du )(?<!n[te]s en situation de )handicap|(?:nature|type|taux) du handicap|rqth"
                      r"|(?:travailleur(?: ?/? ?se)?|travailleuse|personne|vous) ?handicapee?|etat ?(?:de ?)?sante|problemes? de sante"
                      r"|groupe ?sanguin|souffrez vous|grossesse|vous enceinte|certificat medical|antecedents medicaux"
                      # the account, the card and the codes
                      r"|titulaire ?(?:carte|compte)|donnees de (?:la |votre )?carte"
                      r"|(?:validite|expiration) ?(?:de )?(?:(?:la|votre) )?carte"
                      r"|(?:nom|figurant|inscrit|indique) ?(?:sur )?(?:(?:la|votre) )?carte"
                      r"|code de ?(?:confirmation|validation)|code ?d.? ?(?:acces|activation|authentification)"
                      r"|code a usage unique|code (?:recu )?par sms|motdepasse)\b"
                      # Czech: birth, marital status
                      r"|\b(?:(?:dat|datum|misto|rok) ?nar|rodinneho stavu|zenaty|vdana"
                      # health
                      r"|zdravotni(?:ho|m)? ?stavu?|zdravotni ?(?:postizeni|omezeni|znevyhodneni|problemy|potize|zpusobilost)"
                      r"|osob(?:a|ou) se zdravotnim (?:postizenim|omezenim|znevyhodnenim)|zdravotne ?(?:postizen|znevyhodnen)[ya]"
                      r"|(?:druh|typ|stupen) ?postizeni|invalidni(?:ho)? ?duchod(?:u|ce)?|zmenen(?:a|ou) ?pracovni ?schopnost"
                      r"|(?:jste|status) ozp|prukazu? ?(?:ozp|ztp)|krevniskupina|chronick[ae] (?:onemocneni|nemoc)|trpite|tehotenstvi|tehotna"
                      # an identity card, a passport, a national, insurance, tax or licence number, and the birth name
                      r"|prukazu? ?totoznosti|obcank[ayu]|cestovni(?:ho)? ?(?:pasu?|dokladu?)|rč|danove ?(?:identifikacni ?)?cislo"
                      r"|cisl[oa] ?(?:(?:socialniho|zdravotniho) ?)?(?:pojisteni|pojistenc[eu]|pojistky)|cislo ?povoleni ?k ?pobytu"
                      r"|(?:cisl[oa]|c\.?) ?(?:ridicskeho ?prukazu|rp)|rodne(?:ho)? ?(?:prijmeni|jmeno)|za ?svobodna|divci ?(?:jmeno|prijmeni)"
                      # the card, the codes, and the question that opens an account
                      r"|(?:jmeno|prijmeni|uvedene) ?na ?karte|kod ?(?:z )?karty|(?:platebni|kreditni|debetni|bankovni)kart[ay]"
                      r"|(?:bezpecnostni|kontrolni|potvrzovaci|autorizacni|aktivacni|pristupovy|jednorazovy) ?kod"
                      r"|(?:bezpecnostni|kontrolni) ?otazk[au])\b"
                      # German: birth, age, nationality, marital status
                      r"|\b(?:geb ?(?:am|dat|datum|ort|jahr|name)|lebensalter|wie alt (?:sind|bist)|staatszugehorigkeit"
                      r"|(?:personen|zivil|ehe)stand|verheiratet|m(?:a|ae)dchenname|name vor der (?:heirat|ehe)"
                      # health
                      r"|(?<![er]n mit )(?:schwer|geh|seh)?behinderung(?:en)?|behinderungsgrad|gradderbehinderung"
                      r"|(?:schwer|geh|seh)?behindert|schwerbehinderter?"
                      r"|gesundheitszustand|gesundheitlicher? ?(?:einschr(?:a|ae)nkung(?:en)?|beeintr(?:a|ae)chtigung(?:en)?|probleme?|zustand)"
                      r"|vorerkrankung(?:en)?|leiden sie|schwanger(?:schaft)?|ae?rztliches (?:attest|zeugnis)"
                      # an identity card, a passport, an insurance, tax or licence number
                      r"|pass ?(?:nummer|nr)|identit(?:a|ae)tskarte|id ?karte|(?:kranken)?versich(?:erungs|erten) ?(?:nummer|nr)"
                      r"|(?:ahv|rv|sv|st|mwst) ?nr|(?:ahv|rv|mwst) ?nummer|f(?:u|ue)hrerschein ?(?:nummer|nr)|aufenthaltstitel ?(?:nummer|nr)"
                      # the account, the card, the codes, and the question that opens an account
                      r"|konto(?:inhaber(?:in|s)?|verbindung|daten)|blz|(?:name|nummer) auf (?:der|ihrer) karte|inhaber der karte"
                      r"|karte g(?:u|ue)ltig bis|g(?:u|ue)ltigkeit(?:sdatum)? der karte|kartencode|sicherheits ?(?:code|nummer|frage)"
                      r"|(?:best(?:a|ae)tigungs|verifi(?:zierungs|kations)|einmal|zugangs|aktivierungs|authentifizierungs|freischalt) ?code"
                      r"|code (?:aus|per) (?:der )?sms|tan ?nummer|(?:sms code|tan) eingeben"
                      r"|geheim(?:zahl|nummer|code|frage|antwort)|geheime (?:frage|antwort))\b")
# the same in Ukrainian, and as Russian spells it, because pages copy those labels ("Пароль", "Номер картки",
# "Код безпеки", "Дата народження", "Серія паспорта", "ІПН", "ПІН-код", "Номер счёта"), not an invoice ("Номер
# рахунку-фактури") or "Народжених дітей"; gender, citizenship, nationality, age and marital status as `_PRIVATE` has
# them ("Стать", not the verb in "хотите стать частью"; "Вік", not "Вікно"; Russian "Пол" only as the whole label: it
# also means "floor"). Read as written, never as `PrivacyReading.latin` makes it: there a Cyrillic word is half Latin.
# A stem before "\w*" starts a word, so the rest of each word is read once (linear also for "кредитнкредитн…"); the
# invoice look-aheads keep their cap: a longer ending they miss leaves the account number private, the safe side.
_PRIVATE_CYRILLIC = re.compile(r"парол|\bномер[аиу]? (?:карт|рахунк(?!\w{0,3}[\s-]фактур)|сч[её]т(?!\w{0,3}[\s-]фактур))"
                               r"|\b(?:банківськ|банковск|кредитн|платіжн|платежн)\w* карт"
                               r"|\bкод безпек|\bкод безопасн|\bп[іи]н\b|народженн|\bрождени|паспорт"
                               r"|\b(?:іпн|рнокпп|инн)\b|\bідентифікаційн\w* (?:номер|код)"
                               r"|\bстать\b(?! \w|\?)|\bгендер|громадянств|гражданств|національніст|национальност|народніст|народност"
                               r"|\bвік\b|\bвозраст|\bсімейн\w* стан|\bсемейн\w* положени|^[\s*]*пол[\s*:.]*$")
# what a page's autocomplete names as payment or personal: never filled, whatever the label says. One token at a time:
# autocomplete may start with a section or "billing" ("section-a cc-csc", "billing cc-number").
_PRIVATE_AUTO = re.compile(r"cc-.*|bday.*|sex|transaction-.*|current-password|new-password|one-time-code")
# the brands of payment cards (#145): a brand that names nothing else ("Mastercard", "Amex"), and the brands that are also
# a word or a company ("Visa" is a work permit too, "How did you discover us?", "Experience at American Express")
_CARD_BRANDS_ONLY = r"master ?card|amex|jcb|union ?pay|diners club"
_CARD_BRANDS = _CARD_BRANDS_ONLY + r"|visa|discover|maestro|american express"
# short words that are private only as the whole label ("SWIFT", "TIN", "Username"), not inside a question ("Swift experience");
# a card brand that names nothing else, or a list of brands ("Visa / Mastercard", "Visa or Amex"), not "Visa" alone. Linear:
# a sign that joins two brands is no space, so the spaces on each side of it are read one way
_PRIVATE_ALONE = re.compile(r"^[\s*]*(?:swift|bic|tin|sin|d ?o ?b|user ?name|card|karta|karte|carte|tarjeta|" + _CARD_BRANDS_ONLY
                            + r"|(?:" + _CARD_BRANDS + r")(?:\s*(?:/|,|&|\bor\b|\band\b)\s*(?:" + _CARD_BRANDS + r"))+)"
                            r"(?: code| no| number)?[\s*:.]*$")
# what is private only as the end of a part of the field's name (its label, hint, inner name or id, one at a time, its
# "(...)" hints left out): a short code word ("pass", "pan", "nin", the Polish tax number "NIP"); the same in Polish and
# Slovak for a word that means more inside a longer text ("Data ważności", not "Data ważności uprawnień"; "Urodzony/a", not
# "Urodzony lider"; "Dowód", not "Dowód zakupu"); a token or a secret; a key, a code or a token beside a
# word of security ("API key", "SMS code (6 digits)", not "Key skills" or "API key management"); a card by a payment word
# ("Debit card", "Company card", not "Payment card industry experience") (#89) or by a brand ("Visa card", "Amex number",
# not "Visa sponsorship") (#145). In Spanish, French, Czech and German a word that means more inside a longer text or in
# another language ("Género", not "Violencia de género"; "Santé", not "Secteur de la santé"; "DNI" and "NIE", in Polish "days"
# and "no"; "GdB", also the debugger; "TAN", "Pas", "RČ"), a card's date with no card in it, and the question that asks your age
_PRIVATE_WHOLE = re.compile(r"(?:^[\s*]*(?:pass|pan|nino?|nip|ztp(?:/p)?|dowod|(?:urodzon|naroden)[ya](?: ?/ ?a)?"
                            r"|(?:data|termin) ?waznosci|(?:datum|koniec) ?platnosti)|\b(?:tokens?|secrets?)"
                            # Spanish, then French, Czech and German
                            r"|^[\s*¿]*(?:(?:su|tu|votre|ihre?|vase) )?(?:genero|nacionalidades|dni(?: nie)?|nie|nif|nu?ss|rfc|rut|cedula"
                            r"|seguridad ?social|salud|enfermedad(?:es)?(?: cronicas)?|clave|codigo (?:swift|bic)|banco|entidad bancaria"
                            r"|cuantos anos tienes?"
                            r"|(?:(?:fecha|mes|ano) ?(?:de ?)?)?(?:caducidad|vencimiento|expiracion)|nombre del titular"
                            r"|" + _NUMERO + r"(?:documento|identificacion|permis)"
                            r"|genre|cni|nir|(?:cle (?:de )?)?securite ?sociale|sante|handicapee?|maladies?(?: chroniques?)?|mdp|banque"
                            r"|code (?:personnel|sms|swift|bic)"
                            r"|(?:date ?)?(?:d.? ?)?expiration|(?:date ?)?(?:de ?)?(?:fin de )?validite|expire (?:le|fin)|nom du titulaire"
                            r"|pas|ozp|r ?c|zdravi|nemoci|onemocneni|postizeni|kolik (?:je vam|vam je) let|vekova (?:skupina|kategorie)"
                            r"|kod (?:swift|bic)|(?:datum )?expirace|konec ?platnosti|plat(?:nost|i) do"
                            r"|geb|jahrgang|altersgruppe|gesundheit|gd ?b|(?:chronische )?(?:er)?krank(?:heit|ung)(?:en)?|ahv|kreditinstitut"
                            r"|(?:(?:sms|push|m) ?)?tan|g(?:u|ue)ltig(?:keit)?(?: ?bis|sdatum)?|verfalls?datum)"
                            r"|\b(?:karten)?pr(?:u|ue)f(?:nummer|ziffer|code)"
                            r"|\b(?:api|secret|private|access|security|auth(?:entication|orization)?|sms|recovery|backup|activation"
                            r"|verification|confirmation|log ?in|sign ?in|licen[cs]e) ?(?:keys?|codes?|tokens?|pins?)|\bproduct ?keys?"
                            r"|\b(?:debit|credit|payment|prepaid|company|business) ?cards?|\bon (?:the |your )?card|\bcard (?:details|code|pin)"
                            r"|\b(?:" + _CARD_BRANDS + r")(?: ?cards?| no| number))"
                            r"(?: no| number)?[\s*:.?]*$")
# a part that asks what you know ("Experience with access tokens (OAuth)", "Years with API keys", "Досвід роботи з
# паролями", "Опыт работы с паспортами") names no secret of yours. No Cyrillic "years": "Вік, років" asks your age
_ASKS_EXPERIENCE = re.compile(r"experience|\byears?\b|familiar|knowledge|\bskills?\b|досвід|\bстаж|\bзнан|\bопыт")
# the same words as the first word of a part: a Ukrainian or Russian part asks what you know only when it opens with one
# ("Досвід роботи з паролями"), not when one follows the private word ("Пароль досвід")
_OPENS_ASKING_EXPERIENCE = re.compile(r"[\W_]*(?:" + _ASKS_EXPERIENCE.pattern + ")")
# a hint in brackets after a field's name ("SMS code (6 digits)"): one level, no nesting, so it reads in one pass
_HINT = re.compile(r"\([^()]*\)")
# an option that gives consent: the consent words, and the short answers to a consent question ("Accept" / "Decline",
# "Agree" / "Disagree", "I do not accept"); the question it answers is yours
_CONSENT_OPTION = re.compile(r"^[\s*]*(?:yes,? )?(?:i )?(?:agree|accept|consent|certify|confirm|authori[sz]e|acknowledge|decline|disagree)"
                             r"(?:d|s)?\b|\bi (?:hereby |do not |don't )?(?:agree|accept|consent)\b|\bopt[\s-]?(?:in|out)\b"
                             r"|^[\s*]*yes,? (?:keep me|share my)|(?:ne)?souhlas|zustimm|ablehnen|einverstanden|ich stimme|acepto|j.accepte",
                             re.IGNORECASE)
# a text box that asks you to type your consent ("Type I AGREE", "I consent to …"): ordinary questions that only mention
# personal data or a background check stay questions. The same first-person words in the other languages of
# `CONSENT_WORDS` (#145): Czech "Souhlasím", "Přijímám", "Potvrzuji", "Prohlašuji"; German "Ich stimme … zu", "Ich
# willige … ein", "Ich akzeptiere", "Ich bin einverstanden"; Spanish "Acepto", "Doy mi consentimiento"; French "J'accepte",
# "Je confirme". A question ("Souhlasíte …?", "Stimmen Sie … zu?") and a request ("Confirmez votre e-mail") stay questions
_TYPED_CONSENT = re.compile(r"\bi (?:hereby )?(?:agree|consent|accept|confirm|declare|certify)\b|\btype (?:yes|agree|accept|i agree)\b"
                            r"|to certify|to agree"
                            r"|\b(?:souhlas[íi]m|p[řr]ij[íi]m[áa]m|potvrzuji|prohla[šs]uji)\b"
                            r"|\bich (?:hiermit )?(?:" + _GERMAN_SPLIT_CONSENT
                            + r"|(?:akzeptiere|best[äa]tige|erkl[äa]re|versichere|bin (?:damit )?einverstanden)\b)"
                            r"|\b(?:acepto|autorizo|confirmo|declaro|certifico|consiento|doy (?:mi )?consentimiento)\b"
                            r"|\bj['’](?:accepte|autorise)\b|\bje (?:consens|confirme|certifie|d[ée]clare|reconnais)\b", re.IGNORECASE)
# the words a page names a consent field with ("consent_text", "accept_terms"); "conditions" counts only beside "terms"
# ("terms_and_conditions" has "terms"), so "working_conditions" and "medical_conditions" are no consent (#89)
_CONSENT_NAME_WORDS = r"consent|agree|agreement|accept|acceptance|terms|gdpr"
_CONSENT_NAME_WORD = re.compile(r"\b(?:" + _CONSENT_NAME_WORDS + r")\b")
# a text box the page itself names for consent has one of those words in its name or id ("consent_required",
# "termsAccepted"), unless the name also says what else the box holds: a link, an address, a phone, a date, notes
# ("agreement_url", "terms_email", "acceptance_date") (#89)
_NOT_CONSENT_NOUN = re.compile(r"\b(?:url|uri|link|href|e ?mail|phone|tel|site|website|date|notes?|comments?|experience|tool)\b")
# a tick box is never ticked with one of those words, or a word of privacy or marketing, in its inner name: "accept_terms",
# "privacy_current" or "tos" behind "I currently work here" (#89)
_NEVER_TICK_NAME = re.compile(r"\b(?:" + _CONSENT_NAME_WORDS + r"|tos|ccpa)\b|privacy|polic|marketing")
# a question in a list or a set of radios that gives consent in your name: yours to answer, never the model's
# ("Are you authorized to work in …?" is a question about you, not consent: "authorize" alone is)
# ("Do you agree to relocate?" and "Experience with GDPR compliance" are questions about you, not consent)
_CONSENT = re.compile(CONSENT_WORDS, re.IGNORECASE)
_NOT_MINE = re.compile(r"company|employer|organi[sz]ation|school|universit|college|referr|referee|reference|emergency|manager|recruiter"
                       r"|supervisor|\btitle\b|position|\brole\b|degree|skill|user ?name|login|nick|middle ?name")
# what forms ask again and again; when it is not in My details, an open question is drafted instead
SOFT = ("employer", "job_title", "school", "degree", "study_field", "notice_period", "salary", "start")
# asked once per job or per degree: the first such field gets the first entry of the list, the next one the second
LISTED = {"lang_name": ("languages", "language"),
          "employer": ("experience", "employer"), "job_title": ("experience", "title"),
          "job_location": ("experience", "location"), "job_description": ("experience", "description"),
          "school": ("education", "school"), "degree": ("education", "degree"), "study_field": ("education", "field")}
# Languages are asked row by row too: "Language", then how well ("Comprehension", "Overall", "Reading" ...), sometimes a "fluent" box.
_FLUENT = re.compile(FLUENT_WORDS)
_CURRENT_BOX = re.compile(CURRENT_BOX_WORDS, re.IGNORECASE)
_NEVER_TICK = re.compile(NEVER_TICK_WORDS, re.IGNORECASE)
_LANG_NAME = re.compile(r"(?:language|jazyk|sprache)(?: \d+)?(?: name)?")
_LANG_LEVEL = re.compile(r"^(?:comprehension|overall|reading|writing|speaking|listening|spoken|written|proficiency|level|fluency|úroveň)\b|"
                         r"\b(?:language )?(?:proficiency|level)$")
LANG_NEAR = 8                  # a language's row is longer than a job's: name, a box, and up to six levels
NO_LANGUAGE = "The list has no entry for {language}. Choose it yourself."
NO_LEVEL = "My details does not say how well you speak {language}. Add the level there, or choose it yourself."
NO_LEVEL_OPTION = "I could not tell which entry means {level}. Choose it yourself."
MORE_LANGUAGES = "You listed {have} in My details, and this is one more. Add it there, or leave this one out."
LEVEL_CHECK = "Chosen from the level you gave in My details ({level}): check it."
# what a form may call each level, the nearest first: when a form has no "Native", "Fluent" is the next best, and so on down
_LEVEL_WORDS = {"Native": ("native", "mother tongue", "bilingual", "fluent", "proficient", "c2", "advanced"),
                "Fluent": ("fluent", "full professional", "proficient", "c2", "c1", "advanced"),
                "Advanced": ("advanced", "professional working", "upper intermediate", "c1", "b2"),
                "Intermediate": ("intermediate", "conversational", "limited working", "b1", "b2"),
                "Basic": ("basic", "beginner", "elementary", "a2", "a1")}


def language_option(options: list[str], language: str) -> str:
    """The entry of a list that is this language ("Ukrainian", "Ukrainian (Українська)"), or ''."""
    want = " ".join(str(language or "").lower().split())
    if not want:
        return ""
    for option in options:
        if " ".join(str(option).lower().split()) == want:
            return str(option)
    starts = [str(o) for o in options if re.match(rf"{re.escape(want)}\b", " ".join(str(o).lower().split()))]
    return starts[0] if len(starts) == 1 else ""


def level_option(options: list[str], level: str) -> str:
    """The entry of a list that says how well you speak a language, for one of details.LEVELS, or ''.
    The form's own words are tried from the nearest meaning to the next best; among entries with the word, the plainest
    one is taken ("Intermediate" before "Upper Intermediate")."""
    for word in _LEVEL_WORDS.get(str(level), ()):
        found = [str(o) for o in options if re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", re.sub(r"[-_/]", " ", str(o).lower()))]
        if word == "intermediate":
            found = [o for o in found if not re.search(r"upper|pre", o.lower())] or found
        if found:
            return min(found, key=len)
    return ""


# inside a job's row a form also asks where the job was and what you did there: the job's own, not yours and not an open question
_ROW_TEXT = re.compile(r"descri(?:ption|be)|responsibilit|duties|what (?:did you|you did)|achievement|accomplishment|tasks?\b|summary of|"
                       r"náplň práce|popis")
ROW_NEAR = 5                   # a field this close after a job's own field still belongs to that job
NAME_NEAR = 3                  # a surname field this close to a bare "Name" (before or after) makes it the first name
ROW_PLACE = "This asks where the school was, which My details does not hold. Fill it in yourself."
ROW_WORDS = "This asks about your studies in your own words. Write it yourself."
MORE_ROWS = "You listed {have} in My details, and this is one more. Add it there, or type it."
_ROW_START = re.compile(r"\bstart(?:ed)?\b|\bfrom\b|\bbegan\b|date from|\bod\b")       # "od" alone (Czech), not the end of "period"
# "to" ends a job's dates alone or before a date word, a month's name or a hint ("To", "To year", "To Jan", "To Quarter",
# "To (optional)", "To (e.g. 03/2022)", "To the present"), never before another word ("Do you agree to relocate",
# "Which year did you move to Prague") (#89, #133). A month's name or "quarter" ends the dates only after a "to" that opens
# the label ("To Jan"): "Open to March" and "Move to May" ask you. The month names are `_MONTHS`, full and short, escaped.
_MONTHS = {name.lower(): n for n, name in enumerate(calendar.month_name) if name}
_MONTHS.update({name.lower(): n for n, name in enumerate(calendar.month_abbr) if name})


def _either(names: Any) -> str:
    """The names as one regex alternation, each escaped, the longest first ("sept" before "sep")."""
    return "|".join(map(re.escape, sorted(names, key=len, reverse=True)))


_MONTH_NAMES = _either({*_MONTHS, "sept"})
_MONTH_KEYS = _either(_MONTHS)                  # only the names `_MONTHS` holds: `start_day` looks the match up there
_ROW_END = re.compile(r"\bend(?:ed)?\b|\bto\b(?! (?!(?:months?|years?|dates?|day|mm|yy|yyyy|dd|mon|present|the present|now|current|when"
                      r"|optional|e|eg|i|ie|if|or|leave|blank|empty)\b)[^\W\d_])|^\W*to (?:quarter|" + _MONTH_NAMES + r")\b"
                      r"|\buntil\b|\bfinish|\bleft\b|date to|graduat")
# a question asked of you ("Are you willing to start within a month?", "Do you agree to relocate?") is not a job's date
_NOT_A_ROW_DATE = re.compile(r"earliest|availab|can you|notice|birth|expected|preferred|interview|deadline|today|valid|expir|issue"
                             r"|\b(?:are|do|would|will|could) you\b|willing|\bable to\b")
# a question mark leaves a job's date only with one of these words ("When did you start this job?", "Start date (MM/YYYY)?"),
# or on a label of one word ("From?", "To?"): "Start now?" and "Ready to start?" ask you, not about a job
_DATE_WORD = re.compile(r"\b(?:when|dates?|months?|years?|mm|yy|yyyy)\b")
# when you can start: asked as "earliest start date", "available from", "when can you start" (a plain "start date" may be a job's)
_AVAILABLE = re.compile(r"earliest (?:possible )?(?:start|date)|availab|when (?:can|could|would) you (?:start|join|begin)|(?:possible|desired|preferred|expected|proposed) start"
                        r"|date of (?:joining|entry)|joining date|can you start|start working|nástup")
_LONE_START = re.compile(r"\bstart(?:ing)? date\b|\bdate of start\b")
START_UNKNOWN = "Tell me when you can start in About you (under Options), and ask me again. Or pick the date yourself."
START_NO_DATE = "I cannot turn “{text}” (About you) into a date. Pick the date yourself."
START_CHECK = "Worked out from “{text}” in About you: check the date."
_COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def start_day(text: str, today: date | None = None) -> tuple[date | None, bool]:
    """The day meant by what you wrote about when you can start: (the day, whether it was worked out and needs a look).
    "2026-11-01", "1.11.2026", "1 November 2026" are taken as written; "November 2026" is its first day; "immediately" is
    today; "one month", "2 weeks' notice" count from today. Anything else, and a day that has passed, gives (None, False)."""
    today = today or date.today()
    low = " ".join(str(text or "").lower().replace(",", " ").split())
    found, worked = None, False
    try:
        m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", low)
        if m:
            found = date(int(m[1]), int(m[2]), int(m[3]))
        if not found:
            m = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", low)
            if m:
                found = date(int(m[3]), int(m[2]), int(m[1]))
        if not found:
            names = _MONTH_KEYS
            m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({names})\.? (\d{{4}})\b", low) or None
            if m:
                found = date(int(m[3]), _MONTHS[m[2]], int(m[1]))
            else:
                m = re.search(rf"\b({names})\.? (\d{{1,2}})(?:st|nd|rd|th)? (\d{{4}})\b", low)
                if m:
                    found = date(int(m[3]), _MONTHS[m[1]], int(m[2]))
                else:
                    m = re.search(rf"\b({names})\.? (\d{{4}})\b", low)
                    if m:
                        found, worked = date(int(m[2]), _MONTHS[m[1]], 1), True
    except ValueError:
        return None, False                          # the 31st of a month that has 30 days
    if not found:
        if re.search(r"immediate|asap|as soon as possible|right away|at once|straight away|\bnow\b|ihned", low):
            found, worked = today, True
        else:
            m = re.search(r"\b(\d{1,2}|" + "|".join(_COUNT) + r")[ -](day|week|month)s?\b", low)
            if m:
                count = int(m[1]) if m[1].isdigit() else _COUNT[m[1]]
                if m[2] == "month":
                    months = today.month - 1 + count
                    year, month = today.year + months // 12, months % 12 + 1
                    found = date(year, month, min(today.day, calendar.monthrange(year, month)[1]))
                else:
                    found = today + timedelta(days=count * (7 if m[2] == "week" else 1))
                worked = True
    if not found or found < today:
        return None, False
    return found, worked


NO_MONTH = "My details has only the year for this. Add the month there, or pick the date yourself."
CHECK_DAY = "The day is not known, so the first of the month was used: check the date."
SKIPPED = "You asked me to leave it out."
THROWN = "The page threw the value away twice. Type this one yourself."
MONTHS = tuple(name.lower() for name in calendar.month_name[1:])


class RowDate:
    """A job's or a degree's date as My details keeps it: "03/2023" (a month and a year) or "2023" (a year only).
    The one reader of that shape for every kind of date field a form has."""

    def __init__(self, when: str) -> None:
        self.text = str(when or "")
        parts = re.split(r"[./\-]", self.text)
        self.year = parts[-1] if self.text else ""
        self.month = int(parts[0]) if len(parts) == 2 and parts[0].isdigit() and 1 <= int(parts[0]) <= 12 else 0

    def __bool__(self) -> bool:
        return bool(self.text)

    @property
    def mm(self) -> str:
        """The month as two digits ('' when only the year is known)."""
        return f"{self.month:02d}" if self.month else ""


def date_option(options: list[str], when: str) -> tuple[str, str]:
    """The entry of a month list or a year list that is this date ("03/2023"): (entry, '') or ('', why not).
    Which of the two the list is shows in its entries: years are four digits."""
    day = RowDate(when)
    if not day:
        return "", ""
    year, month = day.year, day.month
    plain = [" ".join(str(o).lower().split()) for o in options]
    if sum(1 for o in plain if re.fullmatch(r"(?:19|20)\d{2}", o)) >= 3:
        return next((o for o, p in zip(options, plain) if p == year), ""), ""
    if not month:
        return "", NO_MONTH
    names = (MONTHS[month - 1], MONTHS[month - 1][:3], str(month), f"{month:02d}")
    for o, p in zip(options, plain):
        words = [w for w in re.split(r"[^a-z0-9]+", p) if w]
        if p in names or (words and (words[0] in names or words[-1] in names[:2])):
            return o, ""
    return "", ""
_CURRENT = re.compile(r"\b(?:current|present|latest|most recent|last)\b")
_NOW = re.compile(r"\b(?:current|present)\b")                # "current employer": a job that goes on, never an old one
_OR_LAST = re.compile(r"\b(?:most recent|recent|latest|last|previous)\b")      # "current or most recent employer": the newest job
_NOT_THIS_JOB = re.compile(r"appl|desired|interested|preferred|referr|referee|emergency")
# Fields that name one of your details but ask about somebody or something else.
_PERSONAL = ("first_name", "last_name", "full_name", "street", "location", "city", "country", "postcode", "email", "phone")
_OTHER_PERSON = re.compile(r"spouse|partner|\bparents?\b|guardian|\bkin\b|friend|relative|husband|wife|\b(?:father|mother)\b(?! tongue)|contact (?:person|name)"
                           r"|colleague|mentor|co.?worker|relation|sponsor|nominee|recommender|interviewer|hiring|maiden"
                           r"|sibling|brother|sister|child|daughter|\bson\b|dependent|beneficiary|guarantor|co.?applicant|next of|witness")
# Read in the hint and the page's inner names too, so only words that always mean another person ("referral", "partner companies" do not).
_PEOPLE = re.compile(r"\breferr(?:er|ee)s?\b|\breferees?\b|\breferences?\b|\bemergency\b|\bnext of\b|\bmanager\b|\bsupervisor\b"
                     r"|\bspouse\b|\bguardian\b|\bkin\b")
_NAME_OR_PLACE = ("first_name", "last_name", "full_name", "street", "location", "city", "country", "postcode")
_WORKPLACE = re.compile(r"\bwork\b|office|business")      # "Work address": the employer's, not your home
_PAST_PAY = re.compile(r"\b(?:current|present|previous|last|drawn|prior|past)\b")
_YES_NO = re.compile(r"^(?:are|do|can|will|would|have|is) you\b")
_A_PLACE = re.compile(r"address|phone|e ?mail|\bcity\b|\btown\b|country|post ?code|\bzip\b|web ?site|\burl\b|\blink")


def _yours(key: str, words: str, everything: str = "") -> bool:
    """Whether a field that names one of your details asks for your own value: not a referee's phone, a spouse's
    name, the pay you get now, a yes/no question about being available, or an employer's address. `words` is what
    the label says; `everything` adds its hint and the page's inner names, which are read only for a person
    ("Name" with the inner name "referee_name" is the referee's)."""
    if key in _PERSONAL and (_NOT_MINE.search(words) or _OTHER_PERSON.search(words)):
        return False
    if key in _NAME_OR_PLACE and _PEOPLE.search(everything):                # read in the hint and inner names too
        return False
    if key in ("street", "location", "city", "postcode") and _WORKPLACE.search(words):
        return False
    if key in ("employer", "job_title") and (_NOT_THIS_JOB.search(words) or _A_PLACE.search(words)):
        return False                                # "position applied for", "referee's employer", "employer address"
    if key == "salary" and _PAST_PAY.search(words):
        return False                                # "current salary": not the pay you ask for
    return not (key == "start" and _YES_NO.search(words))


# a first-name word and a last-name word joined ("First and last name", "Jméno a příjmení", "Surname, first name"):
# the whole name in one field. Never two words in a row alone: "Last name" holds "name", "Křestní jméno" two first-name words.
# One list of words for the one-name rules and for the joined rule below, so a new word reaches both.
FIRST_NAME_WORDS = ("first", "given", "fore")
LAST_NAME_WORDS = ("last", "family", "sur")
_FIRST_STEM, _LAST_STEM = "(?:" + "|".join(FIRST_NAME_WORDS) + ")", "(?:" + "|".join(LAST_NAME_WORDS) + ")"
_FIRST_WORD = (_FIRST_STEM + "(?: ?name)?|(?:křestní )?jméno|"
               + "".join("(?<!" + word + " )" for word in LAST_NAME_WORDS) + r"\bname")   # a bare "name", not "Last name"
_LAST_WORD = _LAST_STEM + " ?name|příjmení"
_JOINED = r" ?(?:,|/|&|\+|\band\b|\ba\b) ?"
_BOTH_NAMES = re.compile("(?:" + _FIRST_WORD + ")" + _JOINED + "(?:" + _LAST_WORD + ")|(?:" + _LAST_WORD + ")" + _JOINED + "(?:" + _FIRST_WORD + ")")
# a bare "Name" or "Jméno": the whole name, or only the first name when the form asks the surname in a field of its own
_BARE_NAME = re.compile(r"(?:name|jméno) ?\*?")

# a notice period in English: for the detail that fills it and for the days beside it (`_NOTICE_LABEL`)
_NOTICE_ENGLISH = "notice period|period of notice"
_RULES = (("linkedin", re.compile(r"linked ?in")),
          ("github", re.compile(r"git ?hub")),
          ("email", re.compile(r"e ?mail")),
          ("phone", re.compile(r"phone|mobile|\bcell\b|telefon|\btel\b")),
          ("notice_period", re.compile(_NOTICE_ENGLISH + "|výpovědní")),
          ("start", _AVAILABLE),
          ("salary", re.compile(r"salary|compensation|remuneration|expected pay|pay expectation")),
          ("employer", re.compile(r"(?:current|present|latest|most recent|last) (?:employer|company|organi[sz]ation)|\bemployer\b|^company\b|company ?name")),
          ("job_title", re.compile(r"(?:current|present|latest|most recent|last) (?:job ?)?(?:title|position|role)|\bjob ?title\b|^position\b|^title\b")),
          ("study_field", re.compile(r"field of study|\bmajor\b|area of study|specialisation|specialization|discipline")),
          ("school", re.compile(r"universit|\bschool\b|college|alma mater|institution")),
          ("degree", re.compile(r"\bdegree\b|qualification")),
          ("full_name", _BOTH_NAMES),               # before the first and the last name: it holds both
          ("first_name", re.compile(_FIRST_STEM + r" ?name|\bfname\b|křestní")),
          ("last_name", re.compile(_LAST_WORD + r"|\blname\b")),
          ("full_name", re.compile(r"full ?name|your name|^name\b|\bname$|\bname \*|jméno")),
          ("website", re.compile(r"web ?site|portfolio|personal site|home ?page|\bblog\b|\burl\b")),
          ("postcode", re.compile(r"post ?code|postal|\bzip\b|psč")),
          ("city", re.compile(r"\bcity\b|\btown\b|město|municipality")),
          ("country", re.compile(r"country|země|\bstát\b")),
          ("street", re.compile(r"street|address|ulice")),
          ("location", re.compile(r"location|where are you (?:based|located)|residence")))
_AUTO = {"given-name": "first_name", "family-name": "last_name", "name": "full_name", "email": "email", "tel": "phone",
         "tel-national": "phone", "street-address": "street", "address-line1": "street", "address-level2": "city",
         "postal-code": "postcode", "country": "country", "country-name": "country", "url": "website"}
_LETTER = re.compile(r"cover ?letter|motivation|motivační|průvodní")
_BY_TYPE = {"email": "email", "tel": "phone"}
WHAT = {"job_location": "job's place (under your jobs: Where it was)", "job_description": "description of this job (under your jobs: What you did there)",
        "full_name": "name", "location": "city", "employer": "jobs", "job_title": "jobs", "school": "degrees", "degree": "degrees",
        "study_field": "degrees", "salary": "salary", **{key: label.lower() for key, label in details.LABELS.items()}}


# the Cyrillic and Greek letters that look like a Latin letter, from the Unicode confusables, and the Latin letter each
# shows; and the small capitals inside the Latin blocks ("ʀ", "ɪ", "ꜱ" …) and the IPA "ɑ" and "ɡ": Azerbaijani and
# African alphabets write the other IPA letters ("ə", "ɛ", "ɗ"), so the IPA block counts as Latin. A fixed list is
# enough here: the private words are a closed set of Latin words, so only the look-alikes of their letters matter; a
# word that mixes alphabets is private anyway (`PrivacyReading.mixes_alphabets`). The Greek "μ" reads as "u"
# ("μsername").
_LOOK_ALIKE = str.maketrans(
    "\u0430\u0435\u043e\u0440\u0441\u0443\u0445\u0456\u0458\u0455\u0501\u051b\u051d\u04bb\u04cf\u0475"   # Cyrillic а е о р с у х і ј ѕ ԁ ԛ ԝ һ ӏ ѵ
    "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425\u0406\u0408\u0405\u0423\u051a\u051c\u04c0"   # А В Е К М Н О Р С Т Х І Ј Ѕ У Ԛ Ԝ Ӏ
    "\u03bf\u03b1\u03b5\u03c1\u03bd\u03c4\u03ba\u03b9\u03c5\u03c7\u03bc"   # Greek ο α ε ρ ν τ κ ι υ χ μ
    "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7"   # Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ
    "\u0251\u0261\u0262\u026a\u0274\u0280\u028f\u0299\u029c\u029f\ua730\ua731",   # IPA ɑ ɡ ɢ ɪ ɴ ʀ ʏ ʙ ʜ ʟ, Latin ꜰ ꜱ
    "aeopcyxijsdqwhlv" "ABEKMHOPCTXIJSYQWI" "oaepvtkiuxu" "ABEZHIKMNOPTYX" "agGINRYBHLFS")
# the spacing modifier letters (U+02B0 to U+02FF: "ʼ", "ˈ", "ʰ"). NFKC makes some of them a plain letter ("ʷ" is "w",
# "ˢ" is "s") and leaves the rest, so the privacy rules read a text both ways (`PrivacyReading.latin_readings`): with
# NFKC's letters ("Passʷord" is "Password") and with all of them taken out ("Passʼword" and "Pasʰsword" are "Password")
_MODIFIER_LETTERS = dict.fromkeys(range(0x2B0, 0x300))
# a word: letters only, so digits, "_", "-", an apostrophe (also the letter apostrophe "ʼ" and the other spacing
# modifiers, U+02B0 to U+02FF) and a space cut words
_WORD = re.compile(r"[^\W\d_\u02b0-\u02ff]+")
# the alphabets a word can mix: Latin (with or without a diacritic: "č", "ü", "ł", "ß", "ø", "đ", and the IPA block),
# Cyrillic, Greek, and every other script as one more ("ᴡ" U+1D21, Armenian "Օ", Cherokee "Ꮲ", Coptic "Ⲣ"). Each other
# script counts as the same one, so Japanese "メール履歴" (kana and kanji) is one word in one alphabet. Han, kana
# (also halfwidth), Bopomofo and Hangul count as no alphabet: they are written together with Latin ("Eメール", "CV简历",
# "LinkedIn프로필"); only one such sign alone inside a word hides it (`_EAST_ASIAN_INSIDE`).
_LATIN, _CYRILLIC, _GREEK = (r"A-Za-z\u00c0-\u02af\u1e00-\u1eff\u2c60-\u2c7f\ua720-\ua7ff",
                             r"\u0400-\u052f\u1c80-\u1c8f\u2de0-\u2dff\ua640-\ua69f", r"\u0370-\u03ff\u1f00-\u1fff")
_EAST_ASIAN = (r"\u1100-\u11ff\u3005-\u3007\u3040-\u30ff\u3100-\u318f\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
               r"\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff66-\uffdc\U00020000-\U0003ffff")
_ALPHABETS = (*(re.compile("[" + letters + "]") for letters in (_LATIN, _CYRILLIC, _GREEK)),
              re.compile("[^" + _LATIN + _CYRILLIC + _GREEK + _EAST_ASIAN + "]"))
# one East Asian sign with a letter of another alphabet directly on each side ("Acc口unt", "Passw〇rd", "Пар口ль"): a sign
# that looks like a letter. A real word there has more signs ("WebサイトURL"), or is one of the words for "of", "and", "or"
# ("LinkedInのURL", "WeChat或QQ"); one missing from this list leaves an ordinary field empty, the safe side
_EAST_ASIAN_JOINERS = "のとやか的和或与與及跟의와과나및"
_EAST_ASIAN_INSIDE = re.compile(r"(?<=[^\W\d_" + _EAST_ASIAN + "])(?![" + _EAST_ASIAN_JOINERS + "])[" + _EAST_ASIAN + r"](?=[^\W\d_"
                                + _EAST_ASIAN + "])")
# the whole hint "dní" (Czech, Slovak) or "dni" (Polish) beside a label about notice is its unit, days, not the Spanish
# identity card "DNI" ("DNI (NIF)" still is); both are read without accents. The label and the inner names are never read so
_NOTICE_LABEL = re.compile(r"\bvypoved|\bwypowiedzen|" + _NOTICE_ENGLISH)
_DAYS_HINT = re.compile(r"[\s*]*dni[\s*:.?]*")
# a unit sign, not a letter: the micro sign "µ" before a unit ("µm", "10µg") and the ohm sign "Ω" after a prefix
# ("kΩ"). NFKC makes them the Greek "μ" and "Ω", the letters a page often writes for them, so the rule reads those
_UNIT_SIGN = re.compile(r"(?<![^\W\d_])\u03bc|\u03a9(?![^\W\d_])")


@functools.cache
def _ascii_digits() -> dict[int, str]:
    """The translate table that reads each decimal digit of another script ("٤", "४") as its ASCII digit: every sign
    `\\d` matches (Unicode category Nd). Made once; one pass in C, so a long value stays fast."""
    return {code: str(unicodedata.decimal(chr(code))) for code in range(sys.maxunicode + 1)
            if chr(code).isdecimal() and not "0" <= chr(code) <= "9"}

# the parts of a field's name, in the order they are read
_NAME_KEYS = ("label", "hint", "name", "id")


class PrivacyReading:
    """A text from the page as the privacy rules read it: the name of a field (`_private`) or a typed value
    (`PrivateShape`). `written` is the text as a person reads it (`_readable`); `latin` also reads each look-alike
    Cyrillic, Greek or IPA letter as the Latin letter it shows ("Password" or an IBAN "CZ65 …" typed with a Cyrillic "a"
    U+0430 or "C" U+0421) and each decimal digit of another script as its ASCII digit ("٤١١١"); `latin_readings` adds
    the same reading with no spacing modifier letter (`_MODIFIER_LETTERS`). Only the privacy rules read them: every
    other rule reads `_readable`, so a word written wholly in Cyrillic ("пароль") stays as written."""

    def __init__(self, text: str | None) -> None:
        self._text = text or ""
        self.written = _readable(self._text)

    @property
    def latin(self) -> str:
        """The text with its modifier letters left to NFKC ("Passʷord" is "Password")."""
        return self._folded(self._text)

    @property
    def latin_readings(self) -> tuple[str, str, str]:
        """`latin`, the text with every spacing modifier letter taken out before NFKC ("Passʼword", "Pasʰsword"), and
        the text with every combining mark taken out ("Pássword" with a separate accent U+0301, #145); the same text more
        than once when there is none. A rule that matches any one counts; each is read on its own, as joined their digits
        would make new groups."""
        return (self.latin, self._folded(self._text.translate(_MODIFIER_LETTERS)),
                self._folded(textfmt.unmarked(self._text)))

    @staticmethod
    def _folded(text: str) -> str:
        text = _readable(text).translate(_LOOK_ALIKE)
        return text if text.isascii() else text.translate(_ascii_digits())

    @property
    def mixes_alphabets(self) -> bool:
        """Whether one word holds letters of two alphabets (`_ALPHABETS`), the shape of a hidden word: "Name" with a
        Cyrillic "a", "Парοль" with a Greek "ο", "Passᴡord". "Ім'я / Name" is two words, each in one alphabet; a unit
        sign is no letter (`_UNIT_SIGN`: "Size (µm)", "10 kΩ"), but a "μ" inside a word is ("Accoμnt"). A Latin letter in
        a Cyrillic word ("Прiзвище" with a Latin "i", "ВІС") is mixed too: private on the safe side. An East Asian sign
        is of no alphabet, but one alone inside a word hides it ("Acc口unt", `_EAST_ASIAN_INSIDE`)."""
        if self.written.isascii():
            return False
        words = _WORD.findall(_UNIT_SIGN.sub(" ", self.written))
        if any(map(_EAST_ASIAN_INSIDE.search, words)):
            return True
        if sum(bool(alphabet.search(" ".join(words))) for alphabet in _ALPHABETS) < 2:
            return False                            # one alphabet in the whole text: no word can mix two
        return any(sum(bool(alphabet.search(word)) for alphabet in _ALPHABETS) > 1 for word in words)

    @property
    def private_in_cyrillic(self) -> bool:
        """Whether the text names private information in Ukrainian or Russian (`_PRIVATE_CYRILLIC`: "Пароль", "Стать"),
        as written or as plain words ("номер_картки"), also with its "(...)" hints left out ("Пол (м/ж)"), and asks for
        it: not a part that opens with what you know ("Досвід роботи з паролями"), read without its hints, so "Пароль
        (досвід)" stays private. A private word inside a hint still counts ("Документ (паспорт)")."""
        if not _ALPHABETS[1].search(self.written):
            return False                            # every word of the list is Cyrillic
        plain = _HINT.sub(" ", self.written)
        asked = (plain.lower(), _words({"label": plain}))
        forms = (self.written.lower(), _words({"label": self.written}), *asked)
        return any(map(_PRIVATE_CYRILLIC.search, forms)) and not any(map(_OPENS_ASKING_EXPERIENCE.match, asked))

    @property
    def private_kind(self) -> str:
        """The kind of private question the text asks in any language ("religion", `form_sensitive.KINDS`), or '': read
        with its "(...)" hints and without them, as a whole word counts only alone ("Religia (opcjonalnie)")."""
        return next(filter(None, (form_sensitive.kind_of(_words({"label": text}))
                                  for text in dict.fromkeys((self._text, _HINT.sub(" ", self._text))))), "")


def _private_heading(text: str) -> bool:
    """Whether a heading stands over questions that are always the person's ("Trestní rejstřík")."""
    return bool(form_sensitive.heading_kind(_words({"label": _HINT.sub(" ", text)})))


def _by_around(field: dict[str, Any]) -> list[dict[str, Any]]:
    """A field read by the wider words the page script gave, each in place of its question. For a group of radio buttons: all
    the words around it (`around` in `_ASKED`), and each line above it, alone ("About the role" says nothing of the next
    line) and together (`above`). For every field: its long names, whole (`spelled`). The question is the nearest words,
    cut, and can be a hint ("Choose one"), so what is private or a consent is looked for in the wider texts too. They are
    never shown as the question: they hold other words of the page."""
    lines = field.get("above") or []
    wider = dict.fromkeys([str(field.get("around") or ""), " ".join(reversed(lines)), *lines, *(field.get("spelled") or [])])
    return [{**field, "label": words, "around": "", "above": [], "spelled": []} for words in wider if words]


def _private(field: dict[str, Any]) -> bool:
    """Whether the field is personal or payment information: its name read as written ("DoB", "PassWord") or as
    plain words ("Tax_ID", "Card-number"), with look-alike letters read as Latin ("Password" with a Cyrillic "a"); a
    word that mixes alphabets; the same in Ukrainian or Russian ("Пароль"); a private kind in any language ("Religia",
    `form_sensitive`), also as a heading over the field ("Details" under "Criminal record"); or its autocomplete value
    ("cc-number", "one-time-code"). The planner and the review of a form both ask this, so a value the planner leaves
    alone never goes to Claude in a review either."""
    if any(map(_private, _by_around(field))):
        return True
    readings = {key: PrivacyReading(str(field.get(key) or "")) for key in _NAME_KEYS}
    if any(reading.mixes_alphabets or reading.private_in_cyrillic for reading in readings.values()):
        return True
    if any(_PRIVATE_AUTO.fullmatch(t) for t in _readable(str(field.get("auto") or "")).lower().split()):
        return True
    if any(reading.private_kind for reading in readings.values()) or any(map(_private_heading, field.get("under") or ())):
        return True
    # the whole name in each Latin reading (`PrivacyReading.latin_readings`), once when two are the same
    latin_names = dict.fromkeys(zip(*(reading.latin_readings for reading in readings.values())))
    return any(_names_private(dict(zip(readings, name))) for name in latin_names)


def _names_private(latin: dict[str, str]) -> bool:
    """Whether the parts of a field's name (`_NAME_KEYS`), read as Latin, name personal or payment information, as
    written or as plain words."""
    written = " ".join(latin.values()).lower()
    plain = {key: _words({"label": _HINT.sub(" ", text)}) for key, text in latin.items()}
    if _DAYS_HINT.fullmatch(textfmt.unmarked(_words({"label": latin["hint"]}))) and _NOTICE_LABEL.search(textfmt.unmarked(plain["label"])):
        plain["hint"] = ""
    parts = list(plain.values())
    alone = bool(_PRIVATE_ALONE.match(parts[0]))      # the label only: name="username" on an email box
    whole = any(_PRIVATE_WHOLE.search(part) and not _ASKS_EXPERIENCE.search(part) for part in parts)
    return bool(_PRIVATE.search(written) or _PRIVATE.search(_words(latin)) or alone or whole)


# the dashes from "\u2010" to "\u2015", the minus sign "\u2212", the hyphen bullet "\u2043", the Armenian hyphen "\u058a"
# and the katakana middle dot "\u30fb": each reads as the hyphen "-". The one list of them: the character class, the gaps
# of a card and an IBAN and the dashes of an SSN all come from it.
_DASH_POINTS = (*range(0x2010, 0x2016), 0x2212, 0x2043, 0x058A, 0x30FB)
_DASH_SIGNS = "".join(map(chr, _DASH_POINTS)) + "-"            # the hyphen last, so a character class reads it as itself
_DASHES = dict.fromkeys(_DASH_POINTS, "-")
# a run of digits in groups ("4111 1111 1111 1111", "4111 - 1111 - 1111 - 1111", "4111~1111~1111~1111", "01/05/2024"): a
# gap is one or more signs that are no letter and no digit (spaces, dots, dashes, "~", "*", "#", "•" …); the Luhn check,
# not the gap, tells a card from a list. A sign that belongs to its number is no gap: a currency sign ("4000€ 4500€",
# "$4000-$4500"), a per cent sign ("10% 20%") or a bracket ("1234(5678)", a number with a note). A regex cannot test the
# currency category (Sc), so the signs are read from Unicode once, from the first plane only (the six signs past it
# are rare). No gap sign is a digit, so the run reads in one pass.
_CURRENCY_SIGNS = "".join(sign for sign in map(chr, range(0x10000)) if unicodedata.category(sign) == "Sc")
_GAP_SIGN = r"(?:[^\w" + re.escape(_CURRENCY_SIGNS) + r"%\u2030\u2031()\[\]{}]|_)"
_DIGIT_RUN = re.compile(r"[0-9]+(?:" + _GAP_SIGN + r"+[0-9]+)*")
_DIGIT_GAP = re.compile(r"(" + _GAP_SIGN + r"+)")
# where an IBAN can start: two letters and two check digits at the start of a word; the rest is read from there.
# A gap is any sign that is no letter and no digit (spaces, dots, dashes, "~", "*"), so the groups read in one pass.
_IBAN_GAP_SIGNS = r"[\W_]"
_IBAN_START = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2}[0-9]{2}")
_IBAN_GROUPS = re.compile(r"[A-Za-z0-9]+(?:" + _IBAN_GAP_SIGNS + r"+[A-Za-z0-9]+)*")
_IBAN_GAP = re.compile(_IBAN_GAP_SIGNS + r"+")
# ddd-dd-dddd, with a hyphen, any dash or the minus sign, and no more digits or dashes on either side ("2019-24-1234-5" is no number
# of a person); spaces are no SSN's gap ("123 45 6789" is as likely a phone)
_SSN_DASH = r"[" + _DASH_SIGNS + r"]"
_SSN = re.compile(r"(?<![0-9" + _DASH_SIGNS + r"])([0-9]{3})" + _SSN_DASH + r"([0-9]{2})" + _SSN_DASH + r"([0-9]{4})(?![0-9"
                  + _DASH_SIGNS + r"])")


class PrivateShape:
    """What a typed value looks like, whatever the field is called: a payment card number (13 to 19 digits that pass
    the Luhn check), an IBAN (its check digits give 1 modulo 97) or a US social security number, alone or inside a
    sentence ("My card is 4111.1111.1111.1111, thanks"). The review asks it, so a "Reference" or "Notes" box with such
    a value keeps it private. A phone number, a date, a postcode or an order number that fails the check is no match."""

    CARD_DIGITS = (13, 19)
    YEAR_STARTS = ("19", "20")                      # a group of four that starts so reads as a year; no card number does
    IBAN_LENGTH = (15, 34)                          # the shortest IBAN (Norway) and the longest the standard allows

    def __init__(self, value: str) -> None:
        # "٤" and fullwidth "４" are "4", a Cyrillic "C" (U+0421) is "C", a hidden space goes; each Latin reading once
        self._texts = tuple(dict.fromkeys(PrivacyReading(value).latin_readings))

    @property
    def found(self) -> bool:
        """Any of the three shapes."""
        return self.card or self.iban or self.ssn

    @property
    def card(self) -> bool:
        """A card number: digits in the groups a card is printed in ("4111 1111 1111 1111", "4111.1111.1111.1111", the
        4-6-5 of an American Express card), or one block of 13 to 19 digits, that pass the Luhn check. A card may mix its
        gaps, also inside a longer run ("4111-1111 1111-1111 123", "Card 4111-1111 1111-1111, 12/26"); groups with two
        or more years keep one kind of gap, so a list of years or year ranges is no card ("2019-2021 2021-2023 2023-2025
        2017-2019", "2012-2013 2013-2018", "1005 2019-2021 2021-2023"). A list of dates or versions is not printed in groups of four."""
        for run in (run for text in self._texts for run in _DIGIT_RUN.finditer(text)):
            parts = _DIGIT_GAP.split(run.group())
            groups, gaps = parts[::2], [_gap_kind(gap) for gap in parts[1::2]]
            for first in range(len(groups)):
                if any(_luhn("".join(window)) for window in _card_windows(groups, gaps, first)):
                    return True
        return False

    @property
    def iban(self) -> bool:
        """An IBAN, in groups or in one piece, upper or lower case ("CZ65 0800 0000 1920 0014 5399"): each end of a
        group from 15 to 34 signs is tried, so the words after the number do not hide it."""
        least, most = self.IBAN_LENGTH
        for text, start in ((text, start) for text in self._texts for start in _IBAN_START.finditer(text)):
            # at most `most` signs with a gap of up to two signs (" - ") between each pair: the longest an IBAN can be when written out
            groups = _IBAN_GAP.split(_IBAN_GROUPS.match(text, start.start(), start.start() + 3 * most).group())
            compact = ""
            for group in groups:
                compact += group
                if len(compact) > most:
                    break
                if len(compact) >= least and _mod97(compact[4:] + compact[:4]) == 1:
                    return True
        return False

    @property
    def ssn(self) -> bool:
        """A US social security number: no area 000, 666 or 900-999, no group 00 and no serial 0000 (numbers that are
        never given out)."""
        return any(area not in ("000", "666") and area[0] != "9" and group != "00" and serial != "0000"
                   for text in self._texts for area, group, serial in _SSN.findall(text))


def _gap_kind(gap: str) -> str:
    """What kind of gap cuts a card's groups: "  ", a tab or a new line are all a space, " - ", "‐" and "−" are a dash."""
    return "".join(gap.translate(_DASHES).split()) or " "


def _card_windows(groups: list[str], gaps: list[str], first: int) -> list[list[str]]:
    """The groups from `first` on that are printed as a card: the block alone when it has 13 to 19 digits; groups of 4
    with the last one of 1 to 7 (16 to 19 digits as 4-4-4-4, 4-4-4-7, 4-4-4-4-3); or 4-6-5 and 4-6-4. All gaps of one
    window may mix kinds (a person mixes "-" and " "), unless two or more of its groups read as years
    (`PrivateShape.YEAR_STARTS`): a list of years or year ranges, also after a number ("Room 1005, 2012-2013 2013-2018").
    A window has at most five groups, so a long run is read in one pass."""
    least, most = PrivateShape.CARD_DIGITS
    windows = [groups[first:first + 1]] if least <= len(groups[first]) <= most else []
    if len(groups[first]) != 4:
        return windows
    for last in range(first + 1, min(first + 5, len(groups))):
        window = groups[first:last + 1]
        if len(set(gaps[first:last])) > 1 and sum(g.startswith(PrivateShape.YEAR_STARTS) for g in window) > 1:
            break                              # a longer window keeps both the mixed gaps and the years
        if least <= sum(map(len, window)) <= most and (all(len(g) == 4 for g in window[:-1]) and len(window[-1]) <= 7
                                                       or [len(g) for g in window] in ([4, 6, 5], [4, 6, 4])):
            windows.append(window)
    return windows


def _luhn(digits: str) -> bool:
    """The check digit of a card number: from the right, every second digit doubled (less 9 when over 9), the sum ends in 0."""
    total = sum(int(d) for d in digits[-1::-2]) + sum(2 * int(d) - 9 * (int(d) > 4) for d in digits[-2::-2])
    return total % 10 == 0


def _mod97(text: str) -> int:
    """The IBAN check: letters as numbers (A = 10 … Z = 35), the whole read as one number, modulo 97."""
    return int("".join(str(int(sign, 36)) for sign in text)) % 97


def _consent(field: dict[str, Any], picked: bool = False) -> bool:
    """Whether answering the field gives consent in your name: by its label (a text box's hint says nothing: "We never
    share your personal data" under an email box is no question; its name or id as _consent_name reads them), and
    for a list or radios also by its own words and its options ("Please select one": "I agree" / "I do not agree")."""
    if any(_consent(wider, picked) for wider in _by_around(field)):
        return True
    label = _words({"label": field.get("label")})
    if not picked:
        return bool(_TYPED_CONSENT.search(label) or any(_consent_name(field.get(key)) for key in ("name", "id")))
    if _CONSENT.search(label) or _CONSENT.search(_words(field)):
        return True
    # an option by the short answers only: "Company newsletter" as an answer to "How did you hear about us?" is no consent
    return any(_CONSENT_OPTION.search(str(o)) or re.search(r"\bconsent\b", str(o), re.IGNORECASE) for o in field.get("options") or [])


def _picks_by_options(kind: Any, combo: Any = False) -> bool:
    """Whether a field is answered by picking one of its options (a list, radios, a menu the page draws, a box that lists
    as you type), so that its consent is read by its options too. The planner and the review of a form both ask this."""
    return str(kind or "").lower() in ("select", "radio", "menu") or bool(combo)


def _consent_name(name: Any) -> bool:
    """Whether a field's inner name or id names it for consent ("consent", "acceptTerms", "gdpr_consent_1"), and not for
    something else beside it ("agreement_url")."""
    words = _words({"name": name})
    return bool(_CONSENT_NAME_WORD.search(words) and not _NOT_CONSENT_NOUN.search(words))


# the short answers of a yes-or-no list in the languages the form rules read (English, Czech, German, Spanish, French)
_YES_NO_ANSWER = re.compile(r"[\W_]*(?:yes|no|ano|ne|ja|nein|sí|si|oui|non)[\W_]*")
# an entry that only asks you to pick ("Select…", "-- Please choose --", "Vyberte"), or one of signs only ("--", "…")
_PICK_PROMPT = re.compile(r"[\W_]*(?:(?:select|choose|please|pick|none|vyberte|zvolte|bitte|wählen|seleccione|elija|choisissez"
                          r"|sélectionnez)\b|$)")


def _yes_or_no(options: Any) -> bool:
    """Whether every real entry of a list is a yes or a no ("Started?": "Yes" / "No", "Ano" / "Ne", "Oui" / "Non"), past
    its empty entries and the prompt to pick: such a list asks you, it holds no job's date."""
    if not isinstance(options, list):
        return False
    real = [text for text in (_readable(str(o)).lower() for o in options) if not _PICK_PROMPT.match(text)]
    return bool(real) and all(_YES_NO_ANSWER.fullmatch(text) for text in real)


def _row_date(field: dict[str, Any]) -> str:
    """Which of a job's dates the field is ("row_start", "row_end"), or '' when it is none or a question asked of you.
    Each part of its name (label, hint, inner name, id) is read alone: behind "To" the inner name "q_12" is no word
    that follows "to"."""
    parts = [_words({key: field.get(key)}) for key in ("label", "hint", "name", "id")]
    whole = " ".join(parts)
    asked = any("?" in part and len(part.split()) > 1 for part in parts)
    if _NOT_A_ROW_DATE.search(whole) or (asked and not _DATE_WORD.search(whole)):
        return ""
    if any(_ROW_START.search(part) for part in parts):
        return "row_start"
    return "row_end" if any(_ROW_END.search(part) for part in parts) else ""


# signs that show nothing and are no format sign (Cf): every Unicode Default_Ignorable_Code_Point outside Cf – the
# combining grapheme joiner, the Hangul fillers (NFKC turns "\u3164" and "\uffa0" into "\u1160", so all of them go), the
# Khmer inherent vowels, the Mongolian variation selectors, the variation selectors, the unassigned U+2065 and U+FFF0–U+FFF8,
# and the whole tag block (with the variation selectors supplement) – and the blank braille pattern U+2800. Signs that
# show (U+FFFC, a combining mark over a digit, U+2E3A, U+301C) stay: a person sees them, so they are no hidden trick.
_HIDDEN = frozenset(chr(code) for first, last in (
    (0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2065, 0x2065), (0x2800, 0x2800),
    (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0xE0000, 0xE0FFF)) for code in range(first, last + 1))


def _readable(text: str) -> str:
    """Text as a person reads it: the hidden signs taken out (every format sign, Unicode category Cf: zero-width spaces,
    soft hyphens, bidi marks, "Pass\u200bword"; and the blank signs of `_HIDDEN`: "4111\u2800 1111", "Pass\ufe0fword"),
    then NFKC (fullwidth "Ｐａｓｓｗｏｒｄ" is "Password", and "č" stays one letter). NFKC makes no hidden sign of a sign
    that shows. Every rule that reads a field's name or value reads it through this."""
    if not text.isascii():                          # no hidden sign is ASCII
        text = text.translate(_dropped())           # one pass in C: a long hostile value stays fast
    return unicodedata.normalize("NFKC", text)


@functools.cache
def _dropped() -> dict[int, None]:
    """The translate table of `_readable`: every format sign (Unicode category Cf) and every sign of `_HIDDEN`, each
    taken out. Made once, on the first text that is not ASCII."""
    table = {code: None for code in range(sys.maxunicode + 1) if unicodedata.category(chr(code)) == "Cf"}
    table.update((ord(sign), None) for sign in _HIDDEN)
    return table


def _words(field: dict[str, Any]) -> str:
    """What the page calls the field, as plain lower-case words (firstName, first_name -> first name)."""
    parts = _readable(" ".join(str(field.get(k) or "") for k in _NAME_KEYS))
    parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", parts)
    return " ".join(re.sub(r"[_\-.\[\]:()]+", " ", parts).lower().split())


class Field:
    """One field of a form, as the page reports it (the READ script): what it is called, what kind of
    field it is, and what it asks for. It only reads the page's report and never changes it."""

    def __init__(self, raw: dict[str, Any], at: int = 0) -> None:
        self._raw = raw
        self.at = at                                # its place among the fields of the page

    def get(self, key: str, default: Any = None) -> Any:
        """One value of the page's report, as it gave it."""
        return self._raw.get(key, default)

    @property
    def n(self):
        return self._raw["n"]

    @property
    def kind(self) -> str:
        """The kind of field: "text", "select", "radio", "menu" (drawn by the page), "file" …"""
        return str(self._raw.get("type") or "text").lower()

    @property
    def most(self) -> int:
        """How many characters it takes (0 = no limit)."""
        return int(self._raw.get("most") or 0)

    @property
    def options(self) -> list[str]:
        return list(self._raw.get("options") or [])

    @property
    def filled(self) -> bool:
        return bool(self._raw.get("filled"))

    @property
    def bare(self) -> bool:
        """A file field a person cannot open on the page: not drawn, with no label or button of its own (READ's reach())."""
        return bool(self._raw.get("bare"))

    @property
    def combo(self) -> bool:
        """A text box that opens a list as you type."""
        return bool(self._raw.get("combo"))

    @property
    def picked(self) -> bool:
        """Something you pick (a list, a menu, a box, a file) rather than type."""
        return self.kind in ("select", "radio", "menu", "checkbox", "file") or self.combo

    @property
    def words(self) -> str:
        """What the page calls the field, as plain lower-case words."""
        return _words(self._raw)

    @property
    def name(self) -> str:
        """What to call the field when talking to the person."""
        field = self._raw
        for key in ("label", "hint", "name", "id"):
            value = " ".join(str(field.get(key) or "").split())
            if value:
                return value[:120]
        return f"Field {field.get('n', '')}".strip()

    def meaning(self) -> tuple[str, str]:
        """(what it is, why it is left). The first is a key of the details ("email", "full_name",
"location"), "letter", "question", "choice" (something to pick: see form_choices), or ""
when the field is left to the person."""
        field = self._raw
        kind = str(field.get("type") or "text").lower()
        words = _words(field)
        picked = _picks_by_options(kind, field.get("combo"))
        if kind == "password":
            return "", PASSWORD
        if kind == "file":
            return "file", ""
        if _private(field):
            return "", PRIVATE
        if kind != "checkbox" and _consent(field, picked):
            return "", CONSENT                          # a list, a radio or a text box ("Type I AGREE"): yours alone
        if field.get("part") and kind in ("text", "number", "tel"):
            # one box of a date that is split into a month and a year: the pair's own name says whose date it is
            row = _row_date({"label": field.get("group")})
            return (row, "") if row else ("", DATE)
        if kind in ("date", "month") and _AVAILABLE.search(words):
            return "start", ""
        if kind in ("date", "month") or (kind == "text" and re.search(r"\bdates?\b|mm.?yyyy", words)):
            row = _row_date(field)
            if row:
                return row, ""
            if kind != "text":
                return "", DATE
        if kind in ("week", "time", "datetime-local"):
            return "", DATE
        if kind in ("range", "color"):
            return "", CHOICE
        auto = (str(field.get("auto") or "").lower().split() or [""])[-1]
        what = _AUTO.get(auto) or _BY_TYPE.get(kind) or ""
        # What the person reads comes first: a field labelled "Location" whose inner name is "schoolLocation-1" is a location.
        # Only a field whose label says nothing is judged by the names the page gives it inside.
        shown = _words({"label": field.get("label"), "hint": field.get("hint")})
        asked = _words({"label": field.get("label")}) or shown or words     # whose value it is: the label decides, not its hint
        for seen in ([shown, words] if shown else [words]):
            if what:
                break
            for key, rule in _RULES:
                if rule.search(seen) and _yours(key, asked, words):
                    what = key
                    break
        if what and not _yours(what, asked, words):
            what = ""                                   # the page says "email", the label says "Referee email"
        has_words = bool(re.search(r"[^\W\d_]{2}", str(field.get("label") or "")))
        if kind == "checkbox":                          # the two kinds of tick box that are reported: "I work here now", "I am fluent in this language"
            said = _words({"label": field.get("label")}).strip(" *") or words
            # the label is what a tick says, read in full; an inner name vetoes it only with a word of consent, privacy or
            # marketing: "accept_terms" behind "I currently work here" is refused, "current_notify_1" or "contact_current" is not (#89)
            inner = _words({"name": field.get("name"), "id": field.get("id")})
            if _NEVER_TICK.search(said) or _CONSENT.search(inner) or _NEVER_TICK_NAME.search(inner):
                return "", CHOICE
            if _FLUENT.search(said):
                return "fluent_box", ""
            return ("current_box", "") if _CURRENT_BOX.search(said) else ("", CHOICE)
        if _LANG_NAME.fullmatch(_words({"label": field.get("label")}).strip(" *")):
            return "lang_name", ""                      # "Language" in a list of languages: one of yours, row by row
        if kind == "select" and re.search(r"month|year|date|\bfrom\b|\bto\b|start|end", words) and not _yes_or_no(field.get("options")):
            row = _row_date(field)
            if row:
                return row, ""
        if picked:
            if kind == "select" and what == "country":
                return "country", ""
            return ("choice", "") if has_words else ("", CHOICE)
        if kind == "textarea" and _LETTER.search(words):
            return "letter", ""
        if what and kind == "textarea" and what not in ("street", "location"):
            what = ""                                   # a big box that mentions "name" or "email" is a question, not a detail
        if kind == "number":
            return ("choice", "") if has_words and what not in ("phone", "postcode") else (("", UNKNOWN) if not what else (what, ""))
        if what:
            return what, ""
        label = str(field.get("label") or "").strip()
        if kind == "textarea" or "?" in label or len(label) >= 20:
            return ("question", "") if has_words else ("", UNKNOWN)
        if has_words and kind in ("text", "search") and not (_NOT_MINE.search(words) or _NOT_THIS_JOB.search(words) or _OTHER_PERSON.search(words)):
            return "guess", ""                          # a few words Claude may copy from the CV; never somebody else's name or employer
        return "", UNKNOWN

    def detail(self) -> str:
        """Which of the details a field asks for, whatever kind of field it is ('' = none): a hint for a choice."""
        field = self._raw
        words = _words(field)
        if _private(field):
            return ""
        asked = _words({"label": field.get("label")}) or words
        for key, rule in _RULES:
            if rule.search(words) and _yours(key, asked, words):
                return key
        return ""

    def is_code_list(self) -> bool:
        """Whether a list is one of calling codes ("Czech Republic +420"): most of its entries carry one."""
        field = self._raw
        options = field.get("options") or []
        return str(field.get("type")) == "select" and len(options) >= 10 and sum(1 for o in options if _CODE.search(str(o))) > len(options) * 0.7

    def file_kind(self) -> str:
        """Which file a file field asks for (see `file_kind`)."""
        return file_kind(self._raw)


def name_of(field: dict[str, Any]) -> str:
    """What to call the field when talking to the person."""
    return Field(field).name


def classify(field: dict[str, Any]) -> tuple[str, str]:
    """(what it is, why it is left) for one field as the page reports it: see `Field.meaning`."""
    return Field(field).meaning()


def part_for(part: str, when: str) -> tuple[str, str]:
    """One box of a date that a form splits into a month and a year: (value, '') or ('', why it is left)."""
    day = RowDate(when)
    if not day:
        return "", ""
    if part == "year":
        return day.year, ""
    if part == "month":
        return (day.mm, "") if day.month else ("", NO_MONTH)
    return "", DATE                                 # the day is not known


def when_for(kind: str, when: str) -> tuple[str, str]:
    """A job's or a degree's date ("03/2023", "2023") in the form a field of this kind takes:
    (value, what to check) or ('', why it is left)."""
    day = RowDate(when)
    if not day:
        return "", ""
    year, month = day.year, day.mm
    if kind == "month":
        return (f"{year}-{month}", "") if month else ("", NO_MONTH)
    if kind == "date":
        return (f"{year}-{month}-01", CHECK_DAY) if month else ("", NO_MONTH)
    return (f"{month}/{year}" if month else year), ""


def detail_of(field: dict[str, Any]) -> str:
    """Which of the details a field asks for ('' = none): see `Field.detail`."""
    return Field(field).detail()


def value_for(what: str, mine: dict[str, Any], index: int = 0) -> str:
    """What goes into a field of this kind. `index` counts fields of the same kind on the page: the
    second "Employer" gets your second job."""
    if what in LISTED:
        name, key = LISTED[what]
        rows = details.jobs(mine) if name == "experience" else details.degrees(mine)
        return str(rows[index].get(key) or "") if index < len(rows) else ""
    if what == "salary":
        return details.salary_text(mine)
    if what == "full_name":
        return details.full_name(mine) if mine.get("first_name") and mine.get("last_name") else ""
    if what == "location":
        return ", ".join(part for part in (mine.get("city", ""), mine.get("country", "")) if part) if mine.get("city") else ""
    return str(mine.get(what) or "")


_CODE = re.compile(r"\+\d{1,4}\b")
PHONE_CODE = "The list beside this field shows another country's code than your number has: check both."
NO_CODE = "The list has no entry for the country code of your phone number. Choose it yourself."


def is_code_list(field: dict[str, Any]) -> bool:
    """Whether a list is one of calling codes: see `Field.is_code_list`."""
    return Field(field).is_code_list()


def code_option(options: list[str], phone: str, country: str = "") -> tuple[str, str]:
    """(the entry of a list of calling codes that your number begins with, that code), or ('', ''). The longest code wins
    ("+1684" before "+1"); among countries that share a code, yours."""
    digits = "+" + re.sub(r"\D", "", str(phone or "")) if str(phone or "").strip().startswith("+") else ""
    best: list[str] = []
    code = ""
    for option in options:
        found = _CODE.search(str(option))
        if found and digits.startswith(found.group(0)) and len(digits) > len(found.group(0)) + 3:
            if len(found.group(0)) > len(code):
                best, code = [str(option)], found.group(0)
            elif len(found.group(0)) == len(code):
                best.append(str(option))
    if len(best) > 1 and country:
        mine = country_option([_CODE.sub("", re.sub(r"[^\w\s+().'-]", " ", o)).strip(" ()") for o in best], country)
        best = [o for o in best if mine and mine in _CODE.sub("", re.sub(r"[^\w\s+().'-]", " ", o))] or best
    return (best[0], code) if len(best) == 1 else ("", "")


def national(phone: str, code: str) -> str:
    """Your number without its country code, for a field that has the code in a list beside it."""
    rest = str(phone or "").strip()
    return rest[len(code):].lstrip(" -.") if code and rest.startswith(code) else rest


def country_option(options: list[str], country: str) -> str:
    """The entry of a list that is this country, however the list spells it ("Czech Republic" for Czechia), or ''."""
    want = " ".join(str(country or "").lower().split())
    home = places.country_of(want) or want
    for option in options:
        text = " ".join(str(option or "").lower().split())
        if text and (text == want or (places.country_of(text) or text) == home):
            return str(option)
    return ""


class RowTracker:
    """Which job, degree or language a field belongs to.

    Jobs, degrees and languages are asked row by row. A row ends where one of its fields comes round
    again: the second "Company" starts your second job, whatever fields a row is made of."""

    LISTS = ("experience", "education", "languages")

    def __init__(self) -> None:
        self._row = dict.fromkeys(self.LISTS, 0)          # the row being filled in each list
        self._seen: dict[str, set] = {name: set() for name in self.LISTS}
        self.counts = dict.fromkeys(self.LISTS, 0)       # how many rows the form has, as far as it was read
        self.last = ""                                   # the list whose row is being filled: its dates belong to it
        self._at = -99                                   # where the last field of that row stood

    def place(self, what: str, field: "Field") -> int:
        """The row of a field that names a job, a degree or a language (0 = the first)."""
        name = LISTED[what][0]
        if name == "experience" and _CURRENT.search(field.words):
            return 0                                    # "current employer" is your current job wherever it stands
        if what in self._seen[name]:
            self._row[name] += 1
            self._seen[name] = set()
        self._seen[name].add(what)
        self.last = name
        self.counts[name] = self._row[name] + 1
        return self._row[name]

    def row(self, name: str) -> int:
        """The row being filled in a list."""
        return self._row[name]

    def mark(self, at: int) -> None:
        """A field of the current row stands at `at`."""
        self._at = at

    def within(self, at: int, distance: int) -> bool:
        """Whether a field at `at` is close enough after the current row to belong to it."""
        return bool(self.last) and at - self._at <= distance


class FormPlan:
    """What to do with the empty fields of one page: fill, ask Claude, choose, guess, tick, attach, or leave
    to the person with the reason. `as_dict()` is the shape the rest of the app reads."""

    def __init__(self) -> None:
        self.fill: list[dict] = []
        self.ask: list[dict] = []
        self.choose: list[dict] = []
        self.guess: list[dict] = []
        self.tick: list[dict] = []
        self.attach: list[dict] = []
        self.left: list[dict] = []

    def leave(self, label: str, why: str) -> None:
        self.left.append({"label": label, "why": why})

    def leaves(self, why: str) -> bool:
        """Whether some field is already left for this reason."""
        return any(i["why"] == why for i in self.left)

    def as_dict(self, rows: dict[str, int]) -> dict[str, Any]:
        return {"fill": self.fill, "ask": self.ask, "choose": self.choose, "guess": self.guess, "tick": self.tick,
                "attach": self.attach, "left": self.left, "rows": dict(rows)}


class FormPlanner:
    """Decides, field by field, what to do with a form that is still empty, from the person's details.
    One method for each kind of field; `plan()` goes through them in the order of the page."""

    def __init__(self, fields: list[dict[str, Any]], mine: dict[str, Any], letter: str = "", has_job: bool = False) -> None:
        self._fields = [Field(f, at) for at, f in enumerate(fields)]
        self._kinds = [f.meaning()[0] for f in self._fields]
        self._mine, self._letter, self._has_job = mine, letter, has_job
        self._plan, self._rows = FormPlan(), RowTracker()
        self._codes: dict[int, str] = {}               # where a list of calling codes stands, and the code it shows
        self._asked: set[str] = set()

    def plan(self) -> dict[str, Any]:
        for field in self._fields:
            self._one(field)
        return self._plan.as_dict(self._rows.counts)

    # ── what a field is, in its place on the page ──
    def _meaning(self, field: Field) -> tuple[str, str]:
        at, kind, kinds = field.at, field.kind, self._kinds
        what, why = field.meaning()
        # a "Start date" that belongs to no job (no end date, employer or school near it) asks when you can start
        if what == "row_start" and kind in ("date", "month") and _LONE_START.search(field.words) and not field.filled \
                and not {"row_end", "employer", "job_title", "school", "degree", "study_field"} & set(kinds[max(0, at - 4):at] + kinds[at + 1:at + 5]):
            what = "start"
        # inside a job's row: "Location" is where that job was, and "Role description" is what you did there
        near = self._rows.within(at, ROW_NEAR)
        picked = kind in ("select", "radio", "menu", "checkbox", "file") or field.combo
        if near and not picked and what not in LISTED and what not in ("row_start", "row_end", "start"):
            wordy = _ROW_TEXT.search(field.words) and (what in ("question", "guess") or kind == "textarea")
            if self._rows.last == "experience":
                what = "job_location" if what in ("location", "city") else ("job_description" if wordy else what)
            elif what in ("location", "city"):
                what, why = "", ROW_PLACE
            elif wordy:
                what, why = "", ROW_WORDS
        if self._rows.last == "languages" and self._rows.within(at, LANG_NEAR) and what != "lang_name" and kind != "checkbox" \
                and _LANG_LEVEL.search(_words({"label": field.get("label")}).strip(" *")):
            what = "lang_level"
        if what == "full_name" and "last_name" in kinds[max(0, at - NAME_NEAR):at] + kinds[at + 1:at + NAME_NEAR + 1] \
                and "first_name" not in kinds \
                and _BARE_NAME.fullmatch(_words({"label": field.get("label")}) or field.words):
            what = "first_name"                         # "Jméno" above "Příjmení": the surname has a field of its own
        if what in LISTED or what in ("row_start", "row_end", "current_box", "lang_level", "fluent_box"):
            self._rows.mark(at)
        return what, why

    def _one(self, field: Field) -> None:
        what, why = self._meaning(field)
        if field.is_code_list() and str(self._mine.get("phone") or "").startswith("+"):
            return self._phone_code(field)
        if what == "start" and field.kind in ("date", "month") and not field.filled:
            return self._start_date(field)
        if field.filled:
            if what in LISTED:
                self._rows.place(what, field)            # a row that is filled already is still a row: the next one gets the next job
            return None
        if what == "file":
            return self._file(field)
        if what in ("row_start", "row_end"):
            return self._row_date(field, what)
        if what in ("lang_name", "lang_level", "fluent_box"):
            return self._language(field, what)
        if what == "current_box":
            return self._current_box(field)
        if what == "guess":
            self._plan.guess.append({"n": field.n, "label": field.name, "most": field.most})
        elif not what:
            self._plan.leave(field.name, why)
        elif what == "question":
            self._ask(field)
        elif what == "choice":
            self._choice(field)
        else:
            self._detail(field, what)
        return None

    # ── one method for each kind of field ──
    def _ask(self, field: Field) -> None:
        """An open question: Claude drafts the answer from the CV (one call for the page)."""
        label, question = field.name, str(field.get("label") or "").strip()[:form_answers.MAX_QUESTION]
        if not self._has_job:
            self._plan.leave(label, NO_JOB)
        elif question.lower() in self._asked:
            self._plan.leave(label, "The same question as one above: copy that answer if it fits.")
        elif len(self._plan.ask) >= form_answers.MAX_QUESTIONS:
            self._plan.leave(label, TOO_MANY)
        else:
            self._asked.add(question.lower())
            self._plan.ask.append({"n": field.n, "label": question, "most": field.most})

    def _phone_code(self, field: Field) -> None:
        """The list of calling codes beside a phone field: the code of your own number; the number then goes in without it."""
        if field.filled:
            self._codes[field.at] = str(field.get("code") or "")
            return
        entry, code = code_option(field.options, self._mine["phone"], self._mine.get("country", ""))
        if entry:
            self._codes[field.at] = code
            self._plan.fill.append({"n": field.n, "label": field.name, "value": entry, "kind": "detail"})
        else:
            self._codes[field.at] = ""
            self._plan.leave(field.name, NO_CODE)

    def _start_date(self, field: Field) -> None:
        """When you can start, worked out from what you wrote in Options."""
        said = str(self._mine.get("start") or "").strip()
        day, worked = start_day(said)
        if not said:
            self._plan.leave(field.name, START_UNKNOWN)
        elif not day:
            self._plan.leave(field.name, START_NO_DATE.format(text=said[:60]))
        else:
            self._plan.fill.append({"n": field.n, "label": field.name, "value": day.isoformat()[:7 if field.kind == "month" else 10],
                                    "kind": "detail", "check": START_CHECK.format(text=said[:60]) if worked else ""})

    def _file(self, field: Field) -> None:
        wants = "" if field.bare else field.file_kind()
        if wants:
            self._plan.attach.append({"n": field.n, "label": field.name, "kind": wants, "accept": str(field.get("accept") or "")})
        elif field.bare or not str(field.get("label") or field.get("hint") or "").strip():
            # a file field with no words of its own, or with nothing to open it by, is the page's tool behind its own buttons: said once
            if not self._plan.leaves(FILE_BUTTON):
                self._plan.leave("Files", FILE_BUTTON)
        else:
            self._plan.leave(field.name, FILE)

    def _row_date(self, field: Field, what: str) -> None:
        """The start or end date of the job or degree of this row."""
        name = self._rows.last
        rows = (details.jobs(self._mine) if name == "experience" else details.degrees(self._mine)) if name else []
        entry = rows[self._rows.row(name)] if name and self._rows.row(name) < len(rows) else None
        if entry is None:
            self._plan.leave(field.name, DATE)
            return
        if what == "row_end" and entry.get("current"):
            return                                      # a job that goes on has no end date: the field stays empty, and that is right
        stamp = entry.get("start" if what == "row_start" else "end", "")
        if field.get("part"):
            value, note = part_for(field.get("part"), stamp)
        else:
            value, note = date_option(field.options, stamp) if field.kind == "select" else when_for(field.kind, stamp)
        if value:
            self._plan.fill.append({"n": field.n, "label": field.name, "value": value, "kind": "detail", "check": note})
        else:
            self._plan.leave(field.name, note or DATE)

    def _language(self, field: Field, what: str) -> None:
        """A language of yours, its level, or the box that says you are fluent in it."""
        label, kind = field.name, field.kind
        spoken = details.languages(self._mine)
        index = self._rows.place(what, field) if what == "lang_name" else self._rows.row("languages")
        entry = spoken[index] if self._rows.last == "languages" and index < len(spoken) else None
        options, menu = field.options, kind == "menu" or field.combo
        if entry is None:
            if what != "fluent_box":
                count = f"{len(spoken)} language{'' if len(spoken) == 1 else 's'}"
                self._plan.leave(label, MORE_LANGUAGES.format(have=count) if spoken else NO_DETAIL.format(what="languages"))
        elif what == "fluent_box":
            if entry.get("level") in ("Native", "Fluent"):
                self._plan.tick.append({"n": field.n, "label": label})
        elif what == "lang_level" and not entry.get("level"):
            self._plan.leave(label, NO_LEVEL.format(language=entry["language"]))
        elif menu:                                      # a menu the page draws: its entries are known only once it is open
            self._plan.choose.append({"n": field.n, "kind": "menu", "typed": field.combo, "label": label, "options": [],
                                      "what": what, "value": entry["language"] if what == "lang_name" else entry["level"]})
        elif kind in ("select", "radio"):
            if what == "lang_name":
                value, why = language_option(options, entry["language"]), NO_LANGUAGE.format(language=entry["language"])
            else:
                value, why = level_option(options, entry["level"]), NO_LEVEL_OPTION.format(level=entry["level"])
            if not value:
                self._plan.leave(label, why)
            elif kind == "radio":
                self._plan.choose.append({"n": field.n, "kind": "radio", "typed": False, "label": label, "options": options, "what": what,
                                          "value": entry["language"] if what == "lang_name" else entry["level"]})
            else:
                self._plan.fill.append({"n": field.n, "label": label, "value": value, "kind": "detail",
                                        **({"check": LEVEL_CHECK.format(level=entry["level"])} if what == "lang_level" else {})})
        else:
            self._plan.fill.append({"n": field.n, "label": label, "kind": "detail",
                                    "value": entry["language"] if what == "lang_name" else entry["level"]})

    def _current_box(self, field: Field) -> None:
        """The box "I work here now": ticked when the job of this row goes on."""
        rows = details.jobs(self._mine) if self._rows.last == "experience" else []
        here = self._rows.row("experience")
        if self._rows.last == "experience" and here < len(rows) and rows[here].get("current"):
            self._plan.tick.append({"n": field.n, "label": field.name})

    def _choice(self, field: Field) -> None:
        """A list, a yes/no question or a menu: chosen later by form_choices, with what the field asks about."""
        about, kind = field.detail(), field.kind
        shape = "number" if kind == "number" else ("menu" if kind == "menu" or field.combo else kind)
        self._plan.choose.append({"n": field.n, "kind": shape, "typed": field.combo, "label": field.name,
                                  "options": field.options, "what": about, "value": value_for(about, self._mine) if about else ""})

    def _detail(self, field: Field, what: str) -> None:
        """One of your details, or the letter."""
        label, kind, most, mine = field.name, field.kind, field.most, self._mine
        jobs = details.jobs(mine)
        said = _words({"label": field.name}) or field.words
        if (what in ("employer", "job_title") and _NOW.search(said) and not _OR_LAST.search(said)
                and jobs and not any(j.get("current") for j in jobs)):
            self._plan.leave(label, NO_CURRENT_JOB)
            return
        index = self._rows.place(what, field) if what in LISTED else 0
        value = self._letter if what == "letter" else value_for(what, mine, index)
        if what in LISTED and not value and index:
            have = len(mine.get(LISTED[what][0]) or [])
            if index >= have > 0:                       # the form has more rows than you have jobs or degrees
                count = f"{have} {details.WORD[LISTED[what][0]]}{'' if have == 1 else 's'}"
                self._plan.leave(label, MORE_ROWS.format(have=count))
                return
        if value and what == "country" and kind == "select":
            value = country_option(field.options, value)
            if not value:
                self._plan.leave(label, NO_COUNTRY.format(country=mine["country"]))
                return
        near = [self._codes[k] for k in (field.at - 1, field.at - 2, field.at + 1) if k in self._codes]
        check = ""
        if value and what == "phone" and near and kind in ("text", "tel"):
            if near[0] and value.startswith(near[0]):
                value = national(value, near[0])
            else:
                check = PHONE_CODE
        if value and what == "phone" and most and len(value) > most:
            value = re.sub(r"[ ()./\-]", "", value)     # a short field: the same number without its spaces
        if not value and what in SOFT and (len(str(field.get("label") or "")) >= 20 or "?" in str(field.get("label") or "")):
            self._ask(field)                            # not in My details: drafted like any other question
        elif not value:
            self._plan.leave(label, NO_LETTER if what == "letter" else (START_UNKNOWN if what == "start" else NO_DETAIL.format(what=WHAT.get(what, what))))
        elif most and len(value) > most:
            self._plan.leave(label, TOO_LONG.format(most=most, size=len(value)))
        else:
            self._plan.fill.append({"n": field.n, "label": label, "value": value, "kind": "letter" if what == "letter" else "detail",
                                    **({"check": check} if check else {})})


def plan(fields: list[dict[str, Any]], mine: dict[str, str], letter: str = "", has_job: bool = False) -> dict[str, list]:
    """What to do with each field that is still empty:
    {"fill": [{n, label, value, kind}], "ask": [{n, label, most}], "choose": [{n, kind, typed, label, options, what, value}],
     "left": [{label, why}]}. Fields that already hold something are not touched and not listed. See `FormPlanner`."""
    return FormPlanner(fields, mine, letter, has_job).plan()


def read_answer(text: str) -> dict[str, Any]:
    """What the READ script gave back, checked: a page may answer anything."""
    data = page_reply(text, FORM_REFUSED)
    if data.get("moved") is True:         # read_script(host): another site was in front, and nothing on it was marked
        return {"url": str(data.get("url") or "")[:2000], "title": "", "from": "", "fields": [], "frames": [], "boxes": 0, "adds": [], "moved": True}
    if not isinstance(data.get("fields"), list):
        raise ValueError(FORM_REFUSED)
    fields: list[dict[str, Any]] = []
    first: dict[str, dict[str, Any]] = {}
    for raw in data["fields"][:MAX_FIELDS]:
        if not isinstance(raw, dict) or not isinstance(raw.get("n"), int):
            continue
        fields.append({"n": raw["n"], "filled": bool(raw.get("filled")), "required": bool(raw.get("required")), "combo": bool(raw.get("combo")),
                       "bare": bool(raw.get("bare")), "most": raw.get("most") if isinstance(raw.get("most"), int) else 0,
                       "options": [str(o)[:80] for o in (raw.get("options") or [])[:300]] if isinstance(raw.get("options"), list) else [],
                       **{key: " ".join(str(raw.get(key) or "").split())[:300] for key in ("type", "name", "id", "auto", "label", "hint", "accept", "code", "part", "group", "around")},
                       **_over(raw)})
        if fields[-1]["type"] == "radio":
            _asked_before(fields[-1], first)
    return {"url": str(data.get("url") or ""), "title": str(data.get("title") or "")[:300], "from": str(data.get("from") or "")[:2000], "fields": fields, "moved": False,
            "frames": [str(f)[:300] for f in (data.get("frames") or [])[:5]] if isinstance(data.get("frames"), list) else [],
            "boxes": data.get("boxes") if isinstance(data.get("boxes"), int) else 0,
            "adds": [{"k": a["k"], "text": " ".join(str(a.get("text") or "").split())[:80], "kind": add_kind(str(a.get("text") or ""))}
                     for a in (data.get("adds") or [])[:20] if isinstance(a, dict) and isinstance(a.get("k"), int)] if isinstance(data.get("adds"), list) else []}


def add_kind(words: str) -> str:
    """Which list a button adds a row to, by its words: "experience", "education" or '' (not clear: never pressed)."""
    low = " ".join(str(words or "").lower().split())
    if not re.match(r"\+?\s*add\b", low) or re.search(r"apply|submit|send|next|continue|save|finish|upload|file|attach", low):
        return ""
    work = bool(re.search(r"job|experience|position|employment|employer|work", low))
    study = bool(re.search(r"education|degree|school|qualification|universit|stud", low))
    speak = bool(re.search(r"language", low))
    if speak:
        return "languages" if not work and not study else ""
    return "experience" if work and not study else ("education" if study and not work else "")


def fill_answer(text: str) -> dict[str, Any]:
    data = page_reply(text, "The page did not say what was filled in. Look at the form: outlined fields were filled.")
    numbers = lambda key: [n for n in (data.get(key) or []) if isinstance(n, int)] if isinstance(data.get(key), list) else []   # noqa: E731
    return {"moved": bool(data.get("moved")), "done": numbers("done"), "skipped": numbers("skipped")}


# ── which job a page belongs to ─────────────────────────────────────────────
def host_of(url: str) -> str:
    try:
        return (urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


RUSSIAN = "This app does not work with Russian services, so I do not {doing}."


def plain_problems(fields: list[dict[str, Any]], email: str = "") -> list[dict[str, str]]:
    """What a form read back by REVIEW shows wrong in plain code, without Claude: a required field left empty, a part
    still in [square brackets], an email address that is not yours. [{field, problem}]"""
    problems = []
    for f in fields:
        if f["required"] and not f["filled"]:
            problems.append({"field": f["label"], "problem": "It is required and still empty."})
        elif "[" in f["value"] and "]" in f["value"]:
            problems.append({"field": f["label"], "problem": "It still has a part in [square brackets] to fill in."})
        elif f["kind"] == "email" and email and f["value"].strip() and f["value"].strip().lower() != email.lower():
            problems.append({"field": f["label"], "problem": f"It is not the address in My details ({email})."})
    return problems


class PageAddress:
    """The address of a page the assistant is asked to work on: a web page (http or https, with a host), and never
    a Russian service. One rule for filling in, reading, opening and noticing a page."""

    def __init__(self, url: str) -> None:
        self.url = str(url or "").strip()
        self.host = host_of(self.url)

    @property
    def is_web(self) -> bool:
        return self.url.lower().startswith(("http://", "https://")) and bool(self.host)

    @property
    def refused(self) -> bool:
        """A Russian service: the assistant does nothing there."""
        return mailhosts.never_used(self.host)

    def refusal(self, doing: str) -> str:
        return RUSSIAN.format(doing=doing)


def _address(url: str) -> str:
    parts = urlsplit(str(url or ""))
    return f"{(parts.hostname or '').lower().removeprefix('www.')}{parts.path.rstrip('/')}"


def _named_in(job: dict[str, Any], text: str) -> bool:
    """Whether the company of a job is named in these words: the whole name, in order ("good data" or "gooddata")."""
    kept = email_client.company_tokens(job.get("company", ""))
    name = [w for w in email_client.words_of(job.get("company", "")) if w in kept]
    if not set(name) - email_client.GENERIC_COMPANY_WORDS:
        return False                                # a name made of words many companies share names nobody
    return bool(re.search(rf"\b(?:{' '.join(name)}|{''.join(name)})\b", text))


def _plain(text: str) -> str:
    return " ".join(textfmt.words(text))


def match_job(jobs: list[dict[str, Any]], url: str, title: str, came_from: str = "", text: str = "", opened: str = "") -> str:
    """The id of the one job this page is plainly the form of, or ''.

    A form is rarely at the address of its posting: "Apply" leads to another page, often on another
    site. So, in this order: the address of the posting (of this page, or of the page that led here);
    the company's own name in the page's address or title; the company and the job's title both in
    the words of the page; and the posting you opened from the app a moment ago (`opened`), when the
    page names its company or its title. Two jobs at one company are told apart by their title.
    Anything less certain is left for the person to choose."""
    here = _address(url)
    for where in (here, _address(came_from) if came_from else ""):
        same = [j for j in jobs if where and j.get("url") and _address(j["url"]) == where and urlsplit(j["url"]).path.strip("/")]
        if len(same) == 1:
            return same[0]["id"]
    head, body = _plain(f"{here} {title}"), _plain(text)       # the site's name, the path (boards name the company there), the title
    low = " ".join(str(title or "").lower().split())

    def titled(job, words) -> bool:
        return bool(job.get("title")) and _plain(job["title"]) in words

    named = [j for j in jobs if _named_in(j, head)]
    if len(named) > 1:
        named = [j for j in named if j.get("title") and " ".join(j["title"].lower().split()) in low] or [j for j in named if titled(j, body)]
    if len(named) == 1:
        return named[0]["id"]
    if named:
        return ""                                   # two jobs of one company and nothing tells them apart
    both = [j for j in jobs if _named_in(j, body) and titled(j, f"{head} {body}")]
    if len(both) == 1:
        return both[0]["id"]
    last = next((j for j in jobs if opened and j.get("id") == opened), None)
    if last and (_named_in(last, body) or titled(last, f"{head} {body}")
                 or (came_from and last.get("url") and host_of(came_from) == host_of(last["url"]))):
        return last["id"]
    return ""
