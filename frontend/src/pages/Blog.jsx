import { useEffect, useState } from "react";
import { api } from "../api";
import BlogCard from "../components/BlogCard";

export default function Blog() {
  const [posts, setPosts] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api.blogPosts().then(setPosts).catch((e) => { setPosts([]); setError(e.message); }); }, []);
  const [lead, ...rest] = posts || [];

  return (
    <div className="blog">
      <header className="blog__head">
        <div className="wrap">
          <p>The journal</p>
          <h1>Stories from the trail</h1>
        </div>
      </header>
      <div className="wrap blog__body">
        {posts === null ? <div className="skeleton blog__loading" /> : error ? (
          <div className="empty" role="alert"><strong>We couldn't load the journal</strong><span>{error}</span></div>
        ) : !lead ? (
          <div className="empty"><strong>First story coming soon</strong><span>Trail notes, gear care and routes will appear here.</span></div>
        ) : (
          <>
            <BlogCard post={lead} featured />
            {rest.length > 0 && <div className="blog__grid">{rest.map((p) => <BlogCard key={p.id} post={p} />)}</div>}
          </>
        )}
      </div>
    </div>
  );
}
