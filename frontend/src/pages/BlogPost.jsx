import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import BlogCard, { readingTime } from "../components/BlogCard";
import { date } from "../lib/format";
import { sized, srcSet } from "../lib/img";

// A line starting with "## " is a heading; blank lines separate paragraphs.
function Body({ text }) {
  return text.split(/\n\s*\n/).map((block) => block.trim()).filter(Boolean).map((block, i) => (
    block.startsWith("## ") ? <h2 key={i}>{block.slice(3)}</h2> : <p key={i}>{block}</p>
  ));
}

export default function BlogPost() {
  const { slug } = useParams();
  const [post, setPost] = useState(null);
  const [more, setMore] = useState([]);
  const [failed, setFailed] = useState("");

  useEffect(() => {
    let live = true;
    setPost(null); setFailed("");
    api.blogPost(slug)
      .then((p) => { if (live) { setPost(p); document.title = `${p.title} — Shikhar Outdoor`; window.scrollTo(0, 0); } })
      .catch((e) => { if (live) setFailed(e.status === 404 ? "We couldn't find that story" : e.message); });
    api.blogPosts().then((list) => { if (live) setMore(list.filter((p) => p.slug !== slug).slice(0, 3)); }).catch(() => {});
    return () => { live = false; document.title = "Shikhar Outdoor — Trekking clothing made in Nepal"; };
  }, [slug]);

  if (failed) return <div className="wrap center"><h1 className="display">{failed}</h1><Link to="/blog" className="btn">Back to the journal</Link></div>;
  if (!post) return <div className="wrap page"><div className="skeleton blog__loading" /></div>;

  return (
    <article className="post">
      <header className="post__head">
        <div className="post__inner">
          <Link to="/blog" className="post__back">← The journal</Link>
          <h1>{post.title}</h1>
          <p>{date(post.date)} · {readingTime(post.content)} min read{post.published ? "" : " · Draft"}</p>
        </div>
      </header>
      {post.cover && <div className="post__cover"><img src={sized(post.cover, 1280)} srcSet={srcSet(post.cover)} sizes="100vw" alt="" fetchPriority="high" /></div>}
      <div className="post__inner post__text">
        {post.excerpt && <p className="post__lead">{post.excerpt}</p>}
        <Body text={post.content} />
      </div>
      {more.length > 0 && (
        <section className="wrap post__more" aria-labelledby="more-title">
          <h2 id="more-title">More stories</h2>
          <div className="blog__grid">{more.map((p) => <BlogCard key={p.id} post={p} />)}</div>
        </section>
      )}
    </article>
  );
}
