import { useEffect, useState } from 'react';
import { api, upload } from './api';
import { categories, Notice, statusLabels, units } from './shared';
import { DonationImpact } from './LodgeGuide';
import { DonationCelebration } from './winter/WinterScene';

const blank = { title: '', category: '', size: '', quantity: 1 };
const sizes = ['XS', 'S', 'M', 'L', 'XL', 'One Size'];

export function Volunteer({ token }) {
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState(null);
  const [form, setForm] = useState(blank);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [showMore, setShowMore] = useState('');

  async function load(cursor) {
    const result = await api(token, '/listings' + (cursor ? '?' + new URLSearchParams({cursor}) : ''));
    setItems(previous => cursor ? [...previous, ...result.listings] : result.listings);
    setShowMore(result.nextCursor);
  }

  useEffect(() => { load().catch(error => setError(error.message)); }, [token]);
  useEffect(() => {
    if (!file) { setPreview(''); return; }
    const current = URL.createObjectURL(file);
    setPreview(current);
    return () => URL.revokeObjectURL(current);
  }, [file]);

  const draftId = draft?.listingId;
  useEffect(() => {
    if (!draftId || (!draft?.classificationPending && !['UPLOADING','PROCESSING'].includes(draft?.photoStatus))) return;
    const timer = setInterval(() => api(token, '/listings/' + draftId)
      .then(next => setDraft(current => current?.listingId === draftId ? next : current))
      .catch(error => setError(error.message)), 1200);
    return () => clearInterval(timer);
  }, [token, draftId, draft?.photoStatus, draft?.classificationPending]);

  async function edit(item) {
    setBusy(true); setError(''); setNotice(''); setFile(null);
    try {
      const result = item ? await api(token, '/listings/' + item.listingId) : await api(token, '/listings', 'POST');
      setDraft(result);
      setForm({ title: result.title || '', category: result.category || '', size: result.size || '', quantity: result.listedQuantity || 1 });
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function usePhoto() {
    setBusy(true); setError('');
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error('Choose a photo under 5 MB.');
      const target = await api(token, '/listings/' + draftId + '/photo-upload', 'POST');
      await upload(token, target, file);
      setDraft(await api(token, '/listings/' + draftId));
      setFile(null);
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function save(publish) {
    setBusy(true); setError('');
    try {
      const result = await api(token, '/listings/' + draftId, 'PATCH', {...form, quantity: Number(form.quantity), publish });
      if (publish) {
        setDraft(null); setFile(null); setNotice('Your donation is available for shelters.');
        await load();
      } else {
        setDraft(result);
        setNotice('Draft saved.');
        await load();
      }
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  function field(name, value) { setForm(current => ({...current, [name]: value})); }
  return <>
    <div className="section-heading">
      <div><h1>My donations</h1><p>List winter supplies that are already at the lodge.</p></div>
      {!draft && <button className="primary" disabled={busy} onClick={() => edit()}>Add donation</button>}
    </div>
    <Notice error>{error}</Notice><Notice>{notice}</Notice>
    {notice === 'Your donation is available for shelters.' && <DonationCelebration />}
    {!draft && <DonationImpact listings={items} hasMore={Boolean(showMore)} />}
    {draft && <section className="panel editor">
      <div className="photo-editor">
        {preview || draft.photoUrl ? <img className="photo-preview" src={preview || draft.photoUrl} alt="Donation preview" />
          : <div className="photo-placeholder">✦<span>Donation photo</span></div>}
        <div className="button-row">
          <label className="button secondary">Take photo<input type="file" accept="image/*" capture="environment" onChange={event => setFile(event.target.files[0] || null)} /></label>
          <label className="button secondary">Choose from gallery<input type="file" accept="image/*" onChange={event => setFile(event.target.files[0] || null)} /></label>
          {file && <button disabled={busy} onClick={usePhoto}>Use photo</button>}
        </div>
        {['UPLOADING','PROCESSING'].includes(draft.photoStatus) && <Notice>Waiting for the photo. You can fill in the details meanwhile.</Notice>}
        {draft.photoStatus === 'FAILED' && <Notice error>Photo processing failed. Choose a new JPEG or PNG.</Notice>}
      </div>
      <form onSubmit={event => { event.preventDefault(); save(true); }}>
        <h2>Listing details</h2>
        <label>Title<input required maxLength="100" placeholder="Blue wool gloves" value={form.title} onChange={e => field('title',e.target.value)} /></label>
        <label>Category<select required value={form.category} onChange={e => field('category',e.target.value)}><option value="">Choose a category</option>{Object.entries(categories).map(([id,name]) => <option value={id} key={id}>{name}</option>)}</select></label>
        {draft.suggestedCategory && <button className="text-button" type="button" onClick={() => field('category', draft.suggestedCategory)}>Use suggested category: {categories[draft.suggestedCategory]}</button>}
        <label>Size<select required value={form.size} onChange={e => field('size', e.target.value)}>
          <option value="">Choose a size</option>
          {form.size && !sizes.includes(form.size) && <option value={form.size}>{form.size}</option>}
          {sizes.map(size => <option key={size} value={size}>{size}</option>)}
        </select></label>
        <label>{['GLOVES','SOCKS'].includes(form.category) ? 'Number of pairs' : 'Quantity'}<input required type="number" min="1" max="10000" value={form.quantity} onChange={e => field('quantity',e.target.value)} /></label>
        <div className="button-row">
          <button type="button" className="secondary" onClick={() => {setDraft(null); load().catch(e => setError(e.message));}}>Close</button>
          <button type="button" className="secondary" disabled={busy} onClick={() => save(false)}>Save draft</button>
          <button className="primary" disabled={busy || Boolean(file) || draft.photoStatus !== 'READY'}>Publish listing</button>
        </div>
      </form>
    </section>}
    <div className="grid">{items.map(item => <article key={item.listingId} className="listing" data-category={item.category}>
      {item.thumbnailUrl ? <img src={item.thumbnailUrl} loading="lazy" alt="" /> : <div className="photo-placeholder">✦</div>}
      <div className="listing-copy"><span className="tag">{statusLabels[item.status]}</span><h2>{item.title || 'Untitled draft'}</h2>
      {item.status === 'PUBLISHED' ? <p>{units(item.category,item.availableQuantity)} available · {item.reservedQuantity} reserved · {item.fulfilledQuantity} collected
        {item.missingQuantity > 0 && ' · ' + units(item.category,item.missingQuantity) + ' missing'}</p>
          : <button className="secondary" onClick={() => edit(item)}>Open draft</button>}</div>
    </article>)}</div>
    {showMore && <button className="secondary" onClick={() => load(showMore).catch(e => setError(e.message))}>Load more</button>}
    {!items.length && !draft && <div className="empty">Your donation listings will appear here.</div>}
  </>;
}
