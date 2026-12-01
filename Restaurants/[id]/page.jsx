import { notFound, redirect } from "next/navigation";
import { restaurants } from "../../../data/restaurants";
import RestaurantDetail from "../../../components/RestaurantDetail";

export function generateStaticParams() {
  return restaurants.map((restaurant) => ({ id: restaurant.id }));
}

// Preserve the old demo implementation for reference without showing fake reviews.
async function legacyRestaurantPage({ params }) {
  const { id } = await params;
  const restaurant = restaurants.find((item) => item.id === id);
  if (!restaurant) {
    notFound();
  }

  return <RestaurantDetail restaurantId={restaurant.id} />;
}

void legacyRestaurantPage;
export default function RestaurantPage() {
  redirect("/bites");
}
