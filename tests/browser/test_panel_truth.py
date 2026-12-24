"""What the panel says stays true: after a lost connection, a change by hand or a restart of Home Assistant."""

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import commands, poll, status  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

# From now on nothing answers, as after a lost connection. ``applied``: what the thermostat did before.
CUT_LINK = """applied=>{const next=fakeHass.callWS;window.linkIsUp=false;
  fakeHass.callWS=async m=>{
    if(linkIsUp)return next(m);
    if(applied&&isCommand(m.type))await next(m);
    throw {type:'result',success:false,error:{code:3,message:'Connection lost'}};
  };}"""


# ---- the connection to Home Assistant is lost during a command


@pytest.mark.parametrize(
    ('applied', 'answer'), [(True, 'Cihaz değişikliği doğruladı.'), (False, 'Profil değişikliği uygulanmadı')]
)
def test_only_a_new_state_answers_what_became_of_a_command(page, applied, answer):
    page.evaluate(CUT_LINK, applied)
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('uygulandı mı belli değil')
    for _ in range(4):
        poll(page)
        expect(status(page)).to_contain_text('uygulandı mı belli değil')
    page.evaluate('linkIsUp=true')
    poll(page)
    expect(status(page)).to_contain_text(answer)
    assert commands(page).count('manual') == (1 if applied else 0)


# ---- the thermostat is changed by hand afterwards


def change_by_hand(page, change):
    page.evaluate(f"{change};rev='c'.repeat(64)")
    poll(page)


def test_a_profile_change_that_was_not_applied_is_forgotten_after_a_change_by_hand(page):
    page.evaluate(CUT_LINK, False)
    page.locator('#profile-sleep').click()
    page.evaluate('linkIsUp=true')
    poll(page)
    expect(status(page)).to_contain_text('Profil değişikliği uygulanmadı')
    change_by_hand(page, 'duration=45')  # has nothing to do with it
    expect(status(page)).to_contain_text('Profil değişikliği uygulanmadı')
    change_by_hand(page, "option='away'")
    expect(page.locator('#profile-away')).to_have_attribute('aria-checked', 'true')
    expect(status(page)).to_have_count(0)


@pytest.mark.parametrize('change', ["option='away'", "mode='schedule'", 'profiles.custom=19'])
def test_half_a_target_change_is_forgotten_after_a_change_by_hand(page, change):
    page.evaluate("""()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{
      if(m.operation!=='manual_target')return next(m);
      profiles.custom=m.value;rev='d'.repeat(64);throw {code:'unconfirmed',message:'half'};};}""")
    page.locator('#target-inc').click()
    expect(status(page)).to_contain_text('ama termostat bu profile geçmedi')
    poll(page)
    expect(status(page)).to_contain_text('ama termostat bu profile geçmedi')
    change_by_hand(page, change)
    expect(status(page)).to_have_count(0)
