import logo from "../assets/logo.svg?raw";

// Inline so the logo follows text colour (dark header, light footer).
export function Logo() {
  return <span role="img" aria-label="Shikhar Outdoor" dangerouslySetInnerHTML={{ __html: logo }} />;
}
