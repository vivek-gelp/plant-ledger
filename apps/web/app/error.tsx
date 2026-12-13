"use client";
// Shown when a page cannot load its data (for example the database did not answer).
export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (<>
    <h1>This page could not load</h1>
    <p>The data is safe; we could not reach it just now. This is a problem on our side, not with your plant.</p>
    <p><button type="button" className="button" onClick={() => reset()}>Try again</button> or <a href="/">go to all plants</a>.</p>
  </>);
}
