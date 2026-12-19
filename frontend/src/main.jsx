import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, auth, localMode, signOut } from './api';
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
  const title = registering ? 'Create an account' : 'Sign in';
  const mismatch = checkedConfirmation && password !== confirmPassword;

  async function submit(event) {
    event.preventDefault();
    setError('');
    if (registering && password !== confirmPassword) {
      setCheckedConfirmation(true);
      return;
    }
    setBusy(true);
    try {
      const body = registering ? {email, password, displayName, role,shelterInvite:role === 'SHELTER_COORDINATOR' ? shelterInvite : ''} : {email, password};
      const result = await api(null, registering ? '/auth/register' : '/auth/sign-in', 'POST', body);
      onAccount(result.token);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <Modal title={title} close={close}>
    <form className="auth-form" onSubmit={submit}>
      {registering && <label>Name<input required autoFocus autoComplete="name" maxLength={80}
        value={displayName} onChange={e => setDisplayName(e.target.value)} /></label>}
      <label>Email<input type="email" required autoFocus={!registering} autoComplete="email" maxLength={254}
        value={email} onChange={e => setEmail(e.target.value)} /></label>
      <label>Password<input type="password" required minLength={registering ? 12 : undefined} maxLength={128}
        autoComplete={registering ? 'new-password' : 'current-password'} value={password}
        onChange={e => setPassword(e.target.value)} /></label>
      {registering && <>
        <small>Use at least 12 characters.</small>
        <label>Confirm password<input type="password" required maxLength={128} autoComplete="new-password"
          aria-invalid={mismatch} aria-describedby={mismatch ? 'password-match-error' : undefined}
          value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} /></label>
        {mismatch && <p className="notice error" id="password-match-error" role="alert">Passwords do not match.</p>}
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
      <button type="button" className="text-button" disabled={busy} onClick={() => {
        setPassword(''); setConfirmPassword(''); setCheckedConfirmation(false); setError('');
        changeMode(registering ? 'sign-in' : 'register');
      }}>{registering ? 'Already have an account? Sign in' : 'Create an account'}</button>
    </form>
  </Modal>;
}

function Landing({ mode, openLogin, setMode, onAccount, error }) {
  return <main className="landing">
    <header className="landing-header"><div className="nav-inner"><Brand />
      <nav aria-label="Explore the lodge"><a href="#how-it-works">How it works</a><a href="#donation-categories">What to donate</a><a href="#impact">Impact</a></nav>
      <div className="button-row">
      <button className="hero-secondary" onClick={() => openLogin('sign-in')}>{localMode ? 'Sign in' : 'Sign in or create account'}</button>
      {localMode && <button className="create-account" onClick={() => openLogin('register')}>Create account</button>}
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
    {localMode && mode && <AccountForm {...{mode,onAccount}} changeMode={setMode} close={() => setMode('')} />}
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
  const [token,setToken] = useState(localMode ? sessionStorage.getItem('blanket-session') : null);
  const [profile,setProfile] = useState(null);
  const [mode,setMode] = useState('');
  const [error,setError] = useState('');
  useEffect(() => {
    if (!auth) return;
    const fromCallback = new URLSearchParams(location.search).has('code');
    const renew = user => setToken(user?.expired ? null : user.access_token);
    auth.events.addUserLoaded(renew);
    const current = fromCallback ? auth.signinRedirectCallback() : auth.getUser();
    current.then(user => { if (user) renew(user); }).catch(e => setError(e.message))
      .finally(() => { if (fromCallback) history.replaceState({}, '', '/'); });
    return () => auth.events.removeUserLoaded(renew);
  }, []);
  useEffect(() => {
    if (!token) {setProfile(null);return;}
    let active = true;
    api(token,'/me').then(value => {if (active) setProfile(value);})
      .catch(e => {
        if (!active) return;
        setError(e.message);
        setProfile(null);
        if (localMode && e.status === 401) {
          sessionStorage.removeItem('blanket-session');
          setToken(null);
        }
      });
    return () => {active = false;};
  }, [token]);

  function openLogin(nextMode) {
    setError('');
    if (localMode) setMode(nextMode);
    else auth.signinRedirect().catch(e => setError(e.message));
  }

  function onAccount(value) {
    setError('');
    setMode('');
    sessionStorage.setItem('blanket-session', value);
    setToken(value);
  }

  async function logout() {
    if (!localMode) {signOut().catch(e => setError(e.message));return;}
    try {
      await api(token, '/auth/sign-out', 'POST');
      sessionStorage.removeItem('blanket-session');
      setToken(null);
      setProfile(null);
      setMode('sign-in');
    } catch (failure) { setError(failure.message); }
  }

  return profile ? <Dashboard key={profile.userId} profile={profile} token={token} logout={logout} onProfileChange={setProfile} />
    : <Landing {...{mode,openLogin,setMode,onAccount,error}} />;
}
createRoot(document.getElementById('root')).render(<><WinterScene /><App /></>);
