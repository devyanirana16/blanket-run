import { useEffect, useState } from 'react';
import { api } from './api';
import { PackingBox } from './PackingBox';
import { categories, Modal, Notice, units } from './shared';

const stockRefreshInterval = 15_000;

function watchStock(refresh) {
  function refreshVisible() {
    if (document.visibilityState === 'visible') refresh();
  }

  const timer = window.setInterval(refreshVisible, stockRefreshInterval);
  document.addEventListener('visibilitychange', refreshVisible);
  window.addEventListener('focus', refreshVisible);
  return () => {
    window.clearInterval(timer);
    document.removeEventListener('visibilitychange', refreshVisible);
    window.removeEventListener('focus', refreshVisible);
  };
}

function tiltListing(event) {
  if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const card = event.currentTarget;
  const bounds = card.getBoundingClientRect();
  card.style.setProperty('--tilt-x', (0.5 - (event.clientY - bounds.top) / bounds.height) * 8 + 'deg');
  card.style.setProperty('--tilt-y', ((event.clientX - bounds.left) / bounds.width - 0.5) * 8 + 'deg');
}

function resetTilt(event) {
  event.currentTarget.style.removeProperty('--tilt-x');
  event.currentTarget.style.removeProperty('--tilt-y');
}

export function Inventory({ token, add }) {
  const [items, setItems] = useState([]);
  const [category, setCategory] = useState('');
  const [size, setSize] = useState('');
  const [cursor, setCursor] = useState('');
  const [pages, setPages] = useState(1);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    let inFlight = false;
    setLoading(true);

    async function refresh(showError = false) {
      if (!active || inFlight) return;
      inFlight = true;
      try {
        const refreshed = new Map();
        const filters = new URLSearchParams({ category, size });
        let nextCursor;
        for (let page = 0; page < pages; page += 1) {
          if (nextCursor) filters.set('cursor', nextCursor);
          const result = await api(token, '/listings?' + filters);
          if (!active) return;
          for (const listing of result.listings) refreshed.set(listing.listingId, listing);
          nextCursor = result.nextCursor;
          if (!nextCursor) break;
        }
        setItems([...refreshed.values()]);
        setCursor(nextCursor);
        if (showError) setError('');
      } catch (failure) {
        if (active && showError) setError(failure.message);
      } finally {
        inFlight = false;
        if (active) setLoading(false);
      }
    }

    const initial = window.setTimeout(() => refresh(true), 140);
    const stopWatching = watchStock(refresh);
    return () => { active = false; window.clearTimeout(initial); stopWatching(); };
  }, [token, category, size, pages]);

  function addItem(item) {
    add(item);
    setNotice(item.title + ' added to your cart.');
  }

  return <>
    <section className="inventory-hero">
      <div><p className="lodge-label"><span aria-hidden="true">✦</span> Winter Donation Lodge</p>
        <h1>Winter supplies</h1><p>Find winter clothing and blankets ready for pickup.</p></div>
      <img src="/images/supply-shelf.jpg" alt="" width="780" height="520" />
    </section>
    <div className="filters">
      <div className="category-strip" role="group" aria-label="Filter by category">
        {[['', 'All items'], ...Object.entries(categories)].map(([key, label]) => <button type="button"
          key={key} data-category={key || 'ALL'} aria-pressed={category === key}
          onClick={() => { setPages(1); setCategory(key); }}>{label}</button>)}
      </div>
      <label className="size-filter">Size<input placeholder="Any size" value={size} onChange={e => { setPages(1); setSize(e.target.value); }} /></label>
    </div>
    <Notice error>{error}</Notice><Notice>{notice}</Notice>
    {loading && <p role="status">Loading supplies…</p>}
    {!loading && !items.length && <div className="empty">No listings match your filters.</div>}
    {!loading && items.length > 0 && <div className="inventory-results"><h2>{categories[category] || 'All supplies'}</h2>
      <p>{items.length} {items.length === 1 ? 'listing' : 'listings'} shown</p></div>}
    <div className="grid inventory-grid">{items.map(item => <article className="listing inventory-card" key={item.listingId}
      data-category={item.category} onPointerMove={tiltListing} onPointerLeave={resetTilt}>
      <button className="image-button" aria-label={'View ' + item.title} onClick={() => api(token, '/listings/' + item.listingId).then(setDetail).catch(e => setError(e.message))}><img src={item.thumbnailUrl} alt="" loading="lazy" /></button>
      <div className="listing-copy"><span className="tag">{categories[item.category]}</span><h2>{item.title}</h2><p>{item.size}</p>
      <div className="stock-row"><strong className={item.availableQuantity ? 'in-stock' : 'out-of-stock'}>{item.availableQuantity ? units(item.category,item.availableQuantity) + ' available' : 'Out of stock'}</strong>
        <button className="card-action" disabled={!item.availableQuantity} onClick={() => addItem(item)}><span aria-hidden="true">＋</span> Add to cart</button></div></div>
    </article>)}</div>
    {cursor && <button className="secondary" disabled={loading} onClick={() => setPages(count => count + 1)}>Load more</button>}
    {detail && <Modal title={detail.title} close={() => setDetail(null)}><img className="detail-image" src={detail.photoUrl} alt={detail.title} /><p>{categories[detail.category]} · {detail.size}</p><button className="secondary" autoFocus onClick={() => setDetail(null)}>Close</button></Modal>}
  </>;
}

export function Cart({ token, cart, setCart, storageKey, showOrders }) {
  const [error, setError] = useState('');
  const [submission, setSubmission] = useState(null);
  const busy = submission !== null;
  const progressText = submission === 'check' ? 'Checking reservation…' : 'Reserving items…';
  const [checking, setChecking] = useState(true);
  const [conflicts, setConflicts] = useState([]);
  const pendingKey = storageKey + ':pending';
  const selected = cart.filter(line => line.selected);
  const valid = !checking && selected.length > 0 && selected.every(line => line.quantity > 0 && line.quantity <= line.availableQuantity);
  const pending = JSON.parse(localStorage.getItem(pendingKey) || 'null');
  const listingIds = JSON.stringify(cart.map(line => line.listingId));

  useEffect(() => {
    if (busy) return;
    let active = true;
    let inFlight = false;
    const ids = JSON.parse(listingIds);

    async function refresh(showError = false) {
      if (!active || inFlight) return;
      inFlight = true;
      try {
        const rows = await Promise.all(ids.map(async listingId => {
          try { return await api(token, '/listings/' + listingId); }
          catch (failure) { if (failure.status === 404) return {listingId, availableQuantity: 0}; throw failure; }
        }));
        if (!active) return;
        const freshStock = new Map(rows.map(row => [row.listingId, row]));
        setCart(previous => previous.map(line => {
          const fresh = freshStock.get(line.listingId);
          return fresh ? {...line, ...fresh, selected: Boolean(fresh.availableQuantity && line.selected)} : line;
        }));
      } catch (failure) {
        if (active && showError) setError(failure.message);
      } finally {
        inFlight = false;
        if (active) setChecking(false);
      }
    }

    refresh(true);
    const stopWatching = watchStock(refresh);
    return () => { active = false; stopWatching(); };
  }, [token, listingIds, busy, setCart]);

  function update(id, changes) {
    setCart(previous => previous.map(line => line.listingId === id ? {...line,...changes} : line));
  }

  async function reserve() {
    const attempt = pending || {orderId: crypto.randomUUID(), items: selected.map(({listingId,quantity}) => ({listingId,quantity}))};
    localStorage.setItem(pendingKey, JSON.stringify(attempt));
    setSubmission(pending ? 'check' : 'reserve'); setError(''); setConflicts([]);
    try {
      const order = await api(token, '/orders', 'POST', attempt);
      const reserved = new Set((order.originalItems || order.items).map(item => item.listingId));
      setCart(previous => previous.filter(line => !reserved.has(line.listingId)));
      localStorage.removeItem(pendingKey);
      showOrders(order.orderId);
    } catch (failure) {
      setError(failure.status ? failure.message : 'The connection dropped. Check the same reservation again.');
      if (failure.status && failure.status < 500) localStorage.removeItem(pendingKey);
      if (failure.code === 'STOCK_CHANGED') {
        setConflicts(failure.items.map(line => line.listingId));
        setCart(previous => previous.map(line => {
          const changed = failure.items.find(item => item.listingId === line.listingId);
          return changed ? {...line, availableQuantity: changed.availableQuantity,
            selected: Boolean(changed.availableQuantity && line.selected)} : line;
        }));
      }
    } finally { setSubmission(null); }
  }

  return <>
    <div className="section-heading"><div><h1>Your cart</h1><p>Choose the items you want to reserve for pickup.</p></div></div>
    <Notice error>{error}</Notice>
    {!cart.length && !pending && <div className="empty">Add winter supplies from the inventory to get started.</div>}
    <div className="cart-layout"><div className="basket">{cart.map(line => <article className={'cart-line' + (conflicts.includes(line.listingId) ? ' conflict' : '')} key={line.listingId} data-category={line.category}>
      <input type="checkbox" aria-label={'Include ' + line.title} checked={line.selected} disabled={busy || !!pending || !line.availableQuantity}
        onChange={e => update(line.listingId,{selected:e.target.checked})} />
      <img src={line.thumbnailUrl} alt="" /><div><h2>{line.title}</h2><p>{line.size} · {line.availableQuantity ? units(line.category,line.availableQuantity) + ' available' : 'Out of stock'}</p></div>
      <label>Quantity<input type="number" min="1" max="10000" value={line.quantity} disabled={busy || !!pending}
        onChange={e => update(line.listingId,{quantity:Math.max(1,Number.parseInt(e.target.value,10) || 1)})} /></label>
      <button className="text-button" disabled={busy || !!pending} onClick={() => setCart(previous => previous.filter(item => item.listingId !== line.listingId))}>Remove</button>
    </article>)}</div>
    {(cart.length > 0 || pending) && <aside className="cart-footer" aria-label="Reservation summary">
      <h2>Pickup summary</h2><p>Collect your reservation at the Winter Donation Lodge.</p>
      <div className="cart-count"><span>Selected listings</span><strong>{selected.length}</strong></div>
      <button type="button" className="primary reserve-button" aria-busy={busy} disabled={busy || (!valid && !pending)} onClick={reserve}>
        {submission === 'reserve' && <PackingBox />}
        {submission === 'check' && <img className="checking-sleigh" src="/images/sleigh.webp" alt="" />}
        {busy ? progressText : pending ? 'Check reservation' : 'Reserve ' + selected.length + ' selected ' + (selected.length === 1 ? 'item' : 'items')}
      </button>
      <span className="visually-hidden" role="status">{busy ? progressText : ''}</span>
    </aside>}</div>
  </>;
}
