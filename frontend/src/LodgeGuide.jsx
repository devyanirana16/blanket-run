const steps = [
  ['fold', 'Bring winter supplies', 'Drop items at the lodge and publish a listing with a photo, size, and quantity.'],
  ['list', 'Reserve for a shelter', 'Shelter coordinators choose the items and quantities their community needs.'],
  ['lodge', 'Hand over the supplies', 'A volunteer verifies the shelter’s pickup code at the lodge or on delivery.'],
];

export function LodgeGuide({ openLogin }) {
  return <div className="lodge-guide">
    <section id="how-it-works" className="guide-section">
      <h2>How it works</h2>
      <ol className="lodge-steps">{steps.map(([icon,title,description])=>
        <li key={title}><span className={'route-icon route-'+icon} aria-hidden="true"><i /></span>
          <div><h3>{title}</h3><p>{description}</p></div></li>)}</ol>
    </section>
    <section id="donation-categories" className="guide-section">
      <h2>What to donate</h2>
      <div className="category-portraits">
        {[['blankets','Blankets','Fleece, wool, and quilted blankets.'],
          ['sweater','Jackets & sweaters','Coats, pullovers, and warm layers.'],
          ['gloves','Caps, gloves & socks','Winter accessories, with gloves and socks listed in pairs.']].map(([image,title,description])=>
          <article key={image}><img src={'/images/'+image+'.jpg'} loading="lazy" alt="" />
            <div><h3>{title}</h3><p>{description}</p></div></article>)}
      </div>
      <p className="category-note">For another winter item, choose <strong>Other</strong> when creating your listing.</p>
    </section>
    <section id="impact" className="guide-section impact-invitation">
      <div><h2>Your donation impact</h2>
        <p>See how many of your supplies are available, reserved, or collected. Shelter coordinators can track their pickup totals in My orders.</p></div>
      <button className="secondary" onClick={()=>openLogin('sign-in')}>View my impact <span aria-hidden="true">→</span></button>
    </section>
  </div>;
}

function Figures({title,scope,figures}){
  return <section className="impact-panel" aria-label={title}>
    <div><h2>{title}</h2><p>{scope}</p></div>
    <dl>{figures.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  </section>;
}

export function DonationImpact({listings,hasMore}){
  if(!listings.length) return null;
  const totals=[0,0,0];
  for(const item of listings) {
    if(item.status!=='PUBLISHED') continue;
    totals[0]+=item.availableQuantity ?? 0;
    totals[1]+=item.reservedQuantity ?? 0;
    totals[2]+=item.fulfilledQuantity ?? 0;
  }
  return <Figures title="Donation impact" scope={hasMore?'From the listings shown. Load more to include older donations.':'Across your published listings. Gloves and socks count by the pair.'}
    figures={['Available','Reserved','Collected'].map((label,i)=>[label,totals[i]])} />;
}

export function PickupImpact({orders,loading,volunteer}){
  const states=[['Ready for pickup',['READY_FOR_PICKUP']],['In progress',['HANDOFF_IN_PROGRESS','OUT_FOR_DELIVERY','RETURN_PENDING']],['Collected',['COLLECTED']]];
  return <Figures title="Pickup totals" scope={volunteer?'Orders at your collection point.':'Orders placed by your shelter.'}
    figures={states.map(([label,statuses])=>[label,loading?'—':orders.filter(order=>statuses.includes(order.status)).length])} />;
}
