import { sized, srcSet } from "../lib/img";
import { Link } from "react-router-dom";
import { date } from "../lib/format";
import "../styles/blog.css";

export const readingTime = (text) => Math.max(1, Math.round(text.trim().split(/\s+/).length / 200));

export function BlogCover({ post }) {
  return post.cover ? <img src={sized(post.cover, 960)} srcSet={srcSet(post.cover, 1280)} sizes="(max-width: 860px) 100vw, 33vw" alt="" loading="lazy" decoding="async" /> : <span className="blogcover" aria-hidden="true" />;
}

export default function BlogCard({ post, featured }) {
  return (
    <Link to={`/blog/${post.slug}`} className={`blogcard ${featured ? "blogcard--lead" : ""}`}>
      <span className="blogcard__media"><BlogCover post={post} /></span>
      <span className="blogcard__text">
        <small>{date(post.date)} · {readingTime(post.content)} min read</small>
        <strong>{post.title}</strong>
        {post.excerpt && <span>{post.excerpt}</span>}
      </span>
    </Link>
  );
}
