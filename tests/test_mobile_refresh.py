"""Persistent device grants retain revocation and short access expiry (#742)."""
import json
import pytest
from test_mobile_auth import config, handler  # noqa: F401
import mobile_auth as auth
import mobile_api as api


def paired(config):
    pair = auth.begin(config, 'Synthetic phone', 'ip', True)
    auth.approve(config, 'viewer', pair['user_code'])
    return auth.exchange(config, pair['device_code'])


def test_refresh_after_long_absence_keeps_identity_and_hashed_secrets(config, monkeypatch):
    session = paired(config)
    original = auth.authenticate(config, session['access_token'])
    # Long absence below the inactivity limit (#761 ends sessions after REFRESH_IDLE).
    monkeypatch.setattr(auth.time, 'time', lambda: session['expires_at'] + 60 * 86400)
    with pytest.raises(auth.MobileError):
        auth.authenticate(config, session['access_token'])
    metadata = auth.sessions(config, 'viewer')['sessions'][0]
    assert metadata['persistent'] is True
    assert 'refresh_hash' not in metadata
    renewed = auth.refresh(config, session['refresh_token'])
    assert renewed['session_id'] == original['id']
    assert renewed['expires_at'] == auth.time.time() + auth.SESSION_TTL
    assert auth.authenticate(config, renewed['access_token'])['username'] == 'viewer'
    raw = auth._path(config).read_text()
    assert session['refresh_token'] not in raw and renewed['access_token'] not in raw
    assert auth._path(config).stat().st_mode & 0o777 == 0o600
    with pytest.raises(auth.MobileError):
        auth.authenticate(config, session['refresh_token'])
    # A lost renewal response can be recovered with the device credential.
    again = auth.refresh(config, session['refresh_token'])
    with pytest.raises(auth.MobileError):
        auth.authenticate(config, renewed['access_token'])
    auth.authenticate(config, again['access_token'])
    auth.revoke(config, 'viewer', original['id'])
    with pytest.raises(auth.MobileError):
        auth.refresh(config, session['refresh_token'])
    with pytest.raises(auth.MobileError):
        auth.authenticate(config, again['access_token'])


@pytest.mark.parametrize('change', [{'enabled': False}, {'role': 'operator'}, {'password_hash': 'changed'}])
def test_refresh_rechecks_account_security(config, change):
    session = paired(config)
    users = auth.read_users_store(config)
    users['users'][0].update(change)
    from auth_store import write_users_store
    write_users_store(config, users)
    with pytest.raises(auth.MobileError):
        auth.refresh(config, session['refresh_token'])


def test_logout_all_revokes_refresh_and_pending_grants(config):
    session = paired(config)
    auth.revoke_users(config)
    with pytest.raises(auth.MobileError):
        auth.refresh(config, session['refresh_token'])


def test_refresh_route_origin_contract_and_legacy(config):
    legacy = auth.begin(config, 'Legacy', 'legacy')
    auth.approve(config, 'viewer', legacy['user_code'])
    assert 'refresh_token' not in auth.exchange(config, legacy['device_code'])
    session = paired(config)
    h = handler(config, 'POST', '/api/mobile/v1/refresh', {'Content-Type': 'application/json'})
    payload = {'refresh_token': session['refresh_token']}
    h.headers['Content-Length'] = str(len(json.dumps(payload)))
    h._read_json_body = lambda: payload
    assert api.authorize(h, h.path, 'test')
    assert api.handle(h)['session_id'] == session['session_id']
    h.headers['Origin'] = 'https://example.test'
    assert not api.authorize(h, h.path, 'test')
    assert h.error_status == 403
    for value in [True, 'invalid', session['access_token']]:
        with pytest.raises(auth.MobileError):
            auth.refresh(config, value)
    with pytest.raises(auth.MobileError):
        auth.begin(config, 'Phone', 'ip', 'true')


def test_renewal_rejects_already_authorized_old_command_epoch(config):
    users = auth.read_users_store(config)
    users['users'][0]['role'] = 'operator'
    from auth_store import write_users_store
    write_users_store(config, users)
    pair = auth.begin(config, 'Phone', 'ip', True)
    auth.approve(config, 'viewer', pair['user_code'], True)
    session = auth.exchange(config, pair['device_code'])
    old = auth.authenticate(config, session['access_token'])
    auth.refresh(config, session['refresh_token'])
    with pytest.raises(auth.MobileError) as error:
        auth.command(config, old, 'a' * 32, {}, lambda: pytest.fail('Old epoch executed'))
    assert error.value.api_status == 401


class Clock:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    value = Clock(1_800_000_000.0)
    monkeypatch.setattr(auth.time, 'time', value)
    return value


def test_refresh_rotates_and_retired_reuse_revokes_session(config, clock):
    session = paired(config)
    first = auth.refresh(config, session['refresh_token'])
    assert first['refresh_token'] != session['refresh_token']
    clock.now += auth.REFRESH_GRACE + 1
    second = auth.refresh(config, first['refresh_token'])
    assert auth.authenticate(config, second['access_token'])['id'] == session['session_id']
    # The original grant was retired two rotations ago: a copy is in use.
    with pytest.raises(auth.MobileError) as error:
        auth.refresh(config, session['refresh_token'])
    assert error.value.api_status == 401
    assert auth.sessions(config, 'viewer')['sessions'] == []
    for credential in (second['refresh_token'], first['refresh_token']):
        with pytest.raises(auth.MobileError):
            auth.refresh(config, credential)
    with pytest.raises(auth.MobileError):
        auth.authenticate(config, second['access_token'])


def test_lost_response_grace_retires_the_unreceived_grant(config, clock):
    session = paired(config)
    lost = auth.refresh(config, session['refresh_token'])
    clock.now += auth.REFRESH_GRACE - 1
    recovered = auth.refresh(config, session['refresh_token'])
    assert recovered['refresh_token'] not in (lost['refresh_token'], session['refresh_token'])
    with pytest.raises(auth.MobileError):
        auth.authenticate(config, lost['access_token'])
    clock.now += 1
    assert auth.refresh(config, recovered['refresh_token'])['session_id'] == session['session_id']
    # Whoever holds the never-delivered grant is not the device.
    with pytest.raises(auth.MobileError):
        auth.refresh(config, lost['refresh_token'])
    assert auth.sessions(config, 'viewer')['sessions'] == []


def test_previous_grant_after_grace_revokes(config, clock):
    session = paired(config)
    renewed = auth.refresh(config, session['refresh_token'])
    clock.now += auth.REFRESH_GRACE + 1
    with pytest.raises(auth.MobileError):
        auth.refresh(config, session['refresh_token'])
    with pytest.raises(auth.MobileError):
        auth.refresh(config, renewed['refresh_token'])


def test_inactive_persistent_session_expires_and_is_pruned(config, clock):
    session = paired(config)
    renewed = auth.refresh(config, session['refresh_token'])
    listed = auth.sessions(config, 'viewer')['sessions'][0]
    assert listed['idle_expires_at'] == clock.now + auth.REFRESH_IDLE
    assert not any(key.endswith('hash') or key.endswith('hashes') for key in listed)
    clock.now += auth.REFRESH_IDLE - 60
    kept = auth.refresh(config, renewed['refresh_token'])
    clock.now += auth.REFRESH_IDLE + 1
    with pytest.raises(auth.MobileError) as error:
        auth.refresh(config, kept['refresh_token'])
    assert error.value.api_status == 401
    assert auth.sessions(config, 'viewer')['sessions'] == []
    other = paired(config)
    clock.now += auth.REFRESH_IDLE + 1
    assert auth.sessions(config, 'viewer')['sessions'] == []  # Pruned on load.
    with pytest.raises(auth.MobileError):
        auth.refresh(config, other['refresh_token'])


def test_rotation_store_keeps_digests_only_and_bounds_history(config, clock):
    session = paired(config)
    credential = session['refresh_token']
    issued = [credential]
    for _ in range(auth.RETIRED_LIMIT + 5):
        clock.now += 3600  # Stay below the per-device renewal rate limit.
        credential = auth.refresh(config, credential)['refresh_token']
        issued.append(credential)
    raw = auth._path(config).read_text()
    assert not any(value in raw for value in issued)
    stored = json.loads(raw)['sessions'][0]
    assert len(stored['retired_refresh_hashes']) == auth.RETIRED_LIMIT
    assert auth._path(config).stat().st_mode & 0o777 == 0o600


def test_capabilities_advertise_rotation(config):
    h = handler(config, 'GET', '/api/mobile/v1/capabilities', {})
    data = api.handle(h)
    assert data['refresh_rotation'] is True and data['refresh_idle_days'] == 90
