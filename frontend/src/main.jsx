import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, currentSubject, localMode, signOut } from './api';
import { authenticate } from './cognito';
import { Volunteer } from './Volunteer';
import { Cart, Inventory } from './Shelter';
import { Orders } from './Orders';
import { Profile } from './Profile';
import { Modal, Notice } from './shared';
import { LodgeGuide } from './LodgeGuide';
import { WinterScene } from './winter/WinterScene';
import './style.css';

function Brand() { return <span className="brand"><span className="brand-lantern" aria-hidden="true"><i /></span> Blanket Run</span>; }

function AccountForm({ mode, changeMode, close, onAccount }) {
  const registering = mode === 'register';
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [checkedConfirmation, setCheckedConfirmation] = useState(false);
  const [shelterInvite, setShelterInvite] = useState('');
  const [role, setRole] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [code, setCode] = useState('');
  const [message, setMessage] = useState('');
  const verifying = mode === 'verify';
  const resetting = mode === 'reset';
  const title = {register: 'Create an account', 'sign-in': 'Sign in', verify: 'Verify email',
    forgot: 'Send reset code', reset: 'Reset password'}[mode];

  function switchTo(next) {
    setPassword(''); setConfirmPassword(''); setCheckedConfirmation(false);
    setCode(''); setMessage(''); setError('');
    setRole(''); setShelterInvite(''); setDisplayName('');
    changeMode(next);
  }
  const mismatch = checkedConfirmation && password !== confirmPassword;

  async function submit(event) {
    event.preventDefault();
    setError('');
    if ((registering || resetting) && password !== confirmPassword) {
      setCheckedConfirmation(true);
      return;
    }
    setBusy(true);
    try {
      if (!localMode) {
        setMessage('');
        const next = await authenticate(mode, {email, password, code, displayName});
        if (next === 'done') {
          onAccount(await currentSubject(), {displayName, role, shelterInvite: role === 'SHELTER_COORDINATOR' ? shelterInvite : ''});
        } else if (next === 'sign-in') {
          switchTo(next);
          setMessage('You can now sign in.');
        } else {
          if (next !== 'verify') setPassword('');
          setConfirmPassword(''); setCheckedConfirmation(false); setCode('');
          changeMode(next);
        }
        return;
      }
      const body = registering ? {email, password, displayName, role,shelterInvite:role === 'SHELTER_COORDINATOR' ? shelterInvite : ''} : {email, password};
      const result = await api(null, registering ? '/auth/register' : '/auth/sign-in', 'POST', body);
      onAccount(result.token);
    } catch (failure) {
      if (!localMode && failure.name === 'UserNotConfirmedException') changeMode('verify');
      else setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <Modal title={title} close={busy ? () => {} : close}>
    <form className="auth-form" onSubmit={submit}>
      {registering && <label>Name<input required autoFocus autoComplete="name" maxLength={80}
        value={displayName} onChange={e => setDisplayName(e.target.value)} /></label>}
      <label>Email<input type="email" readOnly={verifying || resetting} required autoFocus={!registering} autoComplete="email" maxLength={254}
        value={email} onChange={e => setEmail(e.target.value)} /></label>
      {(verifying || resetting) && <label>Email code<input required autoFocus autoComplete="one-time-code"
        inputMode="numeric" value={code} onChange={e => setCode(e.target.value)} /></label>}
      {!verifying && mode !== 'forgot' && <label>{resetting ? 'New password' : 'Password'}<input type="password" required minLength={registering || resetting ? 12 : undefined} maxLength={128}
        autoComplete={registering || resetting ? 'new-password' : 'current-password'} value={password}
        onChange={e => setPassword(e.target.value)} /></label>}
      {(registering || resetting) && <>
        <small>Use at least 12 characters.</small>
        <label>Confirm password<input type="password" required maxLength={128} autoComplete="new-password"
          aria-invalid={mismatch} aria-describedby={mismatch ? 'password-match-error' : undefined}
          value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} /></label>
        {mismatch && <p className="notice error" id="password-match-error" role="alert">Passwords do not match.</p>}
      </>}
      {registering && <>
        <label>Account role<select required value={role} onChange={e => setRole(e.target.value)}>
          <option value="">Choose a role</option>
          <option value="VOLUNTEER">Volunteer</option>
          <option value="SHELTER_COORDINATOR">Shelter Coordinator</option>
        </select></label>
        {role === 'SHELTER_COORDINATOR' && <label>Shelter invitation code<input required autoComplete="off" maxLength={128}
          value={shelterInvite} onChange={e => setShelterInvite(e.target.value)} /></label>}
      </>}
      <Notice error>{error}</Notice>
      <button className="primary" disabled={busy}>{busy ? 'Please wait…' : title}</button>
      {message && <small role="status">{message}</small>}
      {verifying && <button type="button" className="text-button" disabled={busy} onClick={async () => {
        setBusy(true); setError(''); setMessage('');
        try {
          await authenticate('resend', {email, code});
          setMessage('A new code has been sent.');
        } catch (e) { setError(e.message); }
        finally { setBusy(false); }
      }}>Resend code</button>}
      {!localMode && mode === 'sign-in' && <button type="button" className="text-button" disabled={busy}
        onClick={() => switchTo('forgot')}>Forgot password?</button>}
      <button type="button" className="text-button" disabled={busy}
        onClick={() => switchTo(mode === 'sign-in' ? 'register' : 'sign-in')}>
        {mode === 'sign-in' ? 'Create an account' : registering ? 'Already have an account? Sign in' : 'Back to sign in'}
      </button>
    </form>
  </Modal>;
}

function Landing({ mode, openLogin, setMode, onAccount, error }) {
  return <main className="landing">
    <header className="landing-header"><div className="nav-inner"><Brand />
      <nav aria-label="Explore the lodge"><a href="#how-it-works">How it works</a><a href="#donation-categories">What to donate</a><a href="#impact">Impact</a></nav>
      <div className="button-row">
      <button className="hero-secondary" onClick={() => openLogin('sign-in')}>Sign in</button>
      <button className="create-account" onClick={() => openLogin('register')}>Create account</button>
    </div></div></header>
    <section className="hero-stage"><div className="hero-copy">
      <p className="eyebrow"><span aria-hidden="true">✧</span> Winter Donation Lodge</p>
      <h1>Share warmth<br /><em>this winter.</em></h1>
      <p className="hero-intro">Give winter clothing. Help shelters find what they need.</p>
      <div className="button-row"><button className="gold" onClick={() => openLogin('register')}>Donate winter clothes <span aria-hidden="true">→</span></button>
        <button className="secondary" onClick={() => openLogin('sign-in')}>Find supplies</button></div>
      <Notice error>{error}</Notice>
    </div><a className="explore-link" href="#how-it-works"><span aria-hidden="true">↓</span> Explore the lodge</a></section>
    <LodgeGuide openLogin={openLogin} />
    {mode && <AccountForm {...{mode,onAccount}} changeMode={setMode} close={() => setMode('')} />}
  </main>;
}

function Dashboard({ profile, token, logout, onProfileChange }) {
  const volunteer = profile.role === 'VOLUNTEER';
  const [tab,setTab] = useState(volunteer ? 'donations' : 'inventory');
  const [recent,setRecent] = useState(null);
  const storageKey = 'blanket-cart:' + profile.shelterId + ':' + profile.userId;
  const [cart,setCart] = useState(() => JSON.parse(localStorage.getItem(storageKey) || '[]'));
  useEffect(() => { localStorage.setItem(storageKey, JSON.stringify(cart)); }, [cart, storageKey]);

  function add(item) {
    if (localStorage.getItem(storageKey + ':pending')) {
      setTab('cart');
      return;
    }
    setCart(previous => {
      const existing = previous.find(row => row.listingId === item.listingId);
      if (!existing) return [...previous, {...item, quantity: 1, selected: true}];
      return previous.map(row => row.listingId === item.listingId ? {...row,...item, selected:true,
        quantity:Math.min(row.quantity + 1,item.availableQuantity)} : row);
    });
  }

  const navigation = volunteer ? [['donations','My donations'],['orders','Pickup orders']] :
    [['inventory','Inventory'],['cart','Cart' + (cart.length ? ' · ' + cart.length : '')],['orders','My orders']];
  navigation.push(['profile','Profile']);
  return <>
    <header className="dashboard-header"><Brand /><nav aria-label="Dashboard">{navigation.map(([key,label]) =>
      <button className={tab === key ? 'selected' : ''} aria-current={tab === key ? 'page' : undefined}
        key={key} onClick={() => {if (key !== 'orders') setRecent(null); setTab(key);}}>{label}</button>)}</nav>
      <div className="account">{profile.profilePhoto && <img className="avatar-small" src={profile.profilePhoto} alt="" />}<span><strong>{profile.displayName}</strong><small>{profile.organization}</small></span>
        <button className="secondary" onClick={logout}>Sign out</button></div></header>
    <main className="dashboard" data-view={tab}>
      {tab === 'donations' && <Volunteer token={token} />}
      {tab === 'inventory' && <Inventory token={token} add={add} />}
      {tab === 'cart' && <Cart token={token} cart={cart} setCart={setCart} storageKey={storageKey}
        showOrders={id => {setRecent(id);setTab('orders');}} />}
      {tab === 'orders' && <Orders token={token} profile={profile} recentOrder={recent} />}
      {tab === 'profile' && <Profile {...{token,profile,onProfileChange}} />}
    </main>
  </>;
}

function App() {
  const [session,setSession] = useState(() => ({token: localMode ? sessionStorage.getItem('blanket-session') : null}));
  const {token, joinAsVolunteer} = session;
  const [profile,setProfile] = useState(null);
  const [mode,setMode] = useState('');
  const [error,setError] = useState('');
  const [setup,setSetup] = useState(false);
  const [details,setDetails] = useState({});
  const [redeeming,setRedeeming] = useState(false);
  const [restoring,setRestoring] = useState(!localMode);
  useEffect(() => {
    if (localMode) return;
    const expired = async () => {
      await signOut().catch(() => {});
      setProfile(null); setSession({}); setSetup(false); setDetails({});
      setMode('sign-in'); setError('Please sign in again.');
    };
    window.addEventListener('session-expired', expired);
    currentSubject().then(token => setSession({token})).catch(e => setError(e.message)).finally(() => setRestoring(false));
    return () => window.removeEventListener('session-expired', expired);
  }, []);
  useEffect(() => {
    if (!token) {setProfile(null);return;}
    let active = true;
    async function loadProfile() {
      try {
        return await api(token, '/me');
      } catch (failure) {
        if (!active || !joinAsVolunteer || !failure.volunteerSignup) throw failure;
      }
      try {
        await api(token, '/me/volunteer-enrollment', 'POST');
      } catch (failure) {
        if (failure.status !== 409) throw failure;
      }
      return api(token, '/me');
    }
    loadProfile().then(value => {if (active) {setProfile(value); setDetails({});}})
      .catch(e => {
        if (!active) return;
        if (!localMode) {
          if (e.status === 401) return;
          if (e.status === 403 && e.volunteerSignup) {
            setSetup('volunteer');
            return;
          }
          if (e.status === 403) {
            setSetup('assignment');
            return;
          }
          setSetup('failure');
        }
        setError(e.message);
        setProfile(null);
        if (localMode && e.status === 401) {
          sessionStorage.removeItem('blanket-session');
          setSession({});
        }
      });
    return () => {active = false;};
  }, [token, joinAsVolunteer]);

  function openLogin(nextMode) {
    setError('');
    setMode(nextMode);
  }

  function onAccount(value, pending) {
    setError('');
    setMode('');
    if (localMode) sessionStorage.setItem('blanket-session', value);
    else setDetails(pending);
    setSession({token: value, joinAsVolunteer: !localMode && pending?.role === 'VOLUNTEER'});
  }

  async function completeAssignment(path, body) {
    setRedeeming(true);
    setError('');
    try {
      await api(token, path, 'POST', body);
      try {
        setProfile(await api(token, '/me'));
      } catch (failure) {
        setSetup('failure');
        throw failure;
      }
      setSetup(false); setDetails({});
    } catch (failure) { setError(failure.message); }
    finally { setRedeeming(false); }
  }

  async function logout() {
    try {
      if (localMode) {
        await api(token, '/auth/sign-out', 'POST');
        sessionStorage.removeItem('blanket-session');
      } else await signOut();
      setDetails({}); setSetup(false); setError('');
      setSession({});
      setProfile(null);
      setMode('sign-in');
    } catch (failure) { setError(failure.message); }
  }

  if (restoring || (!localMode && token && !profile && !setup)) return null;
  if (setup === 'failure') return <Modal title="Unable to load your profile" close={logout}>
    <Notice error>{error}</Notice>
    <button className="primary" onClick={() => location.reload()}>Retry</button>
    <button type="button" className="text-button" onClick={logout}>Sign out</button>
  </Modal>;
  if (setup) return <Modal title="Lodge assignment" close={redeeming ? () => {} : logout}>
    <form className="auth-form" onSubmit={event => {
      event.preventDefault();
      const body = Object.fromEntries(new FormData(event.currentTarget));
      completeAssignment('/me/shelter-invitation', body);
    }}>
      {setup === 'volunteer' ? <button type="button" className="secondary" disabled={redeeming}
        onClick={() => completeAssignment('/me/volunteer-enrollment')}>Join as a volunteer</button> : <>
        <p>Volunteers need lodge approval. Give the lodge your account ID and sign in again after approval.</p>
        <small>{token}</small>
      </>}
      <p>Shelter coordinators can redeem an invitation below.</p>
      <label>Name<input required name="displayName" maxLength={80} defaultValue={details.displayName} /></label>
      <label>Shelter invitation code<input required name="shelterInvite" autoComplete="off"
        maxLength={128} defaultValue={details.shelterInvite} /></label>
      <Notice error>{error}</Notice>
      <button className="primary" disabled={redeeming}>Redeem invitation</button>
      <button type="button" className="text-button" disabled={redeeming} onClick={logout}>Sign out</button>
    </form>
  </Modal>;
  return profile ? <Dashboard key={profile.userId} profile={profile} token={token} logout={logout} onProfileChange={setProfile} />
    : <Landing {...{mode,openLogin,setMode,onAccount,error}} />;
}
createRoot(document.getElementById('root')).render(<><WinterScene /><App /></>);
