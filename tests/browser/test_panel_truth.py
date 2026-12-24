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
