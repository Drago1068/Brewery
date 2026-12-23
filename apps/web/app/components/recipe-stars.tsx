/** A recipe's stars to one decimal, drawn as partly filled stars. */
export function RecipeStars({ rating, showNumber = true }: { rating: number; showNumber?: boolean }) {
  return (
    <span className="recipe-stars" role="img" aria-label={`${rating.toFixed(1)} of 5 stars`}>
      <span className="star-track" aria-hidden="true">★★★★★<span className="star-fill" style={{ width: `${(rating / 5) * 100}%` }}>★★★★★</span></span>
      {showNumber && <span className="star-number" aria-hidden="true">{rating.toFixed(1)}</span>}
    </span>
  );
}
