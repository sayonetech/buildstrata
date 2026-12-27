import type { ActionFunctionArgs } from "react-router";
import { authenticate } from "../shopify.server";

// Mandatory compliance webhook: delete what the app keeps about one customer of the shop.
// The app keeps no customer data yet (prisma/schema.prisma holds sessions only).
// TODO: once the app stores customer data, delete payload.customer's (and payload.orders_to_redact's) here.
export const action = async ({ request }: ActionFunctionArgs) => {
  const { shop, topic } = await authenticate.webhook(request);
  console.log(`Received ${topic} webhook for ${shop}`);
  return new Response();
};
