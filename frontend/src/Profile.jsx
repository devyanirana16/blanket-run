import { useEffect, useState } from 'react';
import { api } from './api';
import { Notice } from './shared';

const genders = ['Woman', 'Man', 'Non-binary', 'Self-described', 'Prefer not to say'];

function encodePicture(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1]);
    reader.onerror = () => reject(new Error('The image could not be read.'));
    reader.readAsDataURL(file);
  });
}

export function Profile({ token, profile, onProfileChange }) {
  const [form, setForm] = useState(() => ({
    displayName: profile.displayName, age: profile.age ?? '',
    gender: profile.gender || '', address: profile.address || '',
  }));
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const coordinator = profile.role === 'SHELTER_COORDINATOR';

  useEffect(() => {
    if (!file) {setPreview('');return;}
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function field(name, value) {
    setForm(current => ({...current,[name]:value}));
  }

  async function update(work, success) {
    setBusy(true);setError('');setNotice('');
    try {
      const result = await work();
      onProfileChange(result);
      setNotice(success);
      return true;
    } catch (failure) {
      setError(failure.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save(event) {
    event.preventDefault();
    await update(() => api(token, '/me', 'PATCH', {
      ...form, age: form.age === '' ? null : Number(form.age),
    }), 'Profile saved.');
  }

  async function savePhoto() {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setError('Choose a JPEG or PNG under 2 MB.');
      return;
    }
    const saved = await update(async () => api(token, '/me/photo', 'PUT', {
      photo: await encodePicture(file),
    }), 'Profile photo updated.');
    if (saved) setFile(null);
  }

  return <>
    <div className="section-heading"><div><h1>My profile</h1><p>Manage your photo and personal details.</p></div></div>
    <Notice error>{error}</Notice><Notice>{notice}</Notice>
    <div className="profile-layout">
      <section className="panel profile-photo">
        <h2>Profile photo</h2>
        {preview || profile.profilePhoto
          ? <img className="avatar-large" src={preview || profile.profilePhoto} alt="Your profile" />
          : <div className="avatar-large avatar-initial" aria-label="No profile photo">{profile.displayName.slice(0,1).toUpperCase()}</div>}
        <label className="button secondary">Choose photo<input type="file" accept="image/jpeg,image/png" disabled={busy}
          onChange={e => {setFile(e.target.files[0] || null);e.target.value='';setError('');}} /></label>
        <small>JPEG or PNG, up to 2 MB.</small>
        {file && <div className="button-row">
          <button className="primary" disabled={busy} onClick={savePhoto}>Save photo</button>
          <button className="secondary" disabled={busy} onClick={() => setFile(null)}>Discard</button>
        </div>}
        {profile.profilePhoto && !file && <button className="text-button" disabled={busy}
          onClick={() => update(() => api(token, '/me/photo', 'DELETE'), 'Profile photo removed.')}>Remove photo</button>}
      </section>
      <section className="panel profile-details">
        <h2>Personal details</h2>
        <form onSubmit={save}>
          <label>Full name<input required maxLength={80} autoComplete="name" value={form.displayName}
            onChange={e => field('displayName',e.target.value)} /></label>
          <div className="profile-row">
            <label>Age <small>Optional</small><input type="number" min="1" max="120" step="1" value={form.age}
              onChange={e => field('age',e.target.value)} /></label>
            <label>Gender <small>Optional</small><select value={form.gender} onChange={e => field('gender',e.target.value)}>
              <option value="">Select gender</option>{genders.map(gender => <option key={gender}>{gender}</option>)}
            </select></label>
          </div>
          <label>Address <small>Optional</small><textarea rows="3" autoComplete="street-address" maxLength={300}
            value={form.address} onChange={e => field('address',e.target.value)} /></label>
          <dl className="profile-membership">
            <div><dt>Account role</dt><dd>{coordinator ? 'Shelter Coordinator' : 'Volunteer'}</dd></div>
            {coordinator && <div><dt>Shelter name</dt><dd>{profile.shelterName || profile.organization}</dd></div>}
            {!coordinator && profile.organization && <div><dt>Collection point</dt><dd>{profile.organization}</dd></div>}
          </dl>
          <button className="primary" disabled={busy}>Save details</button>
        </form>
      </section>
    </div>
  </>;
}
