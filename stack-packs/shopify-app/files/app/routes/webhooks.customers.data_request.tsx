import type { ActionFunctionArgs } from "react-router";
import { authenticate } from "../shopify.server";

// Mandatory compliance webhook (https://shopify.dev/docs/apps/build/compliance/privacy-law-compliance): a customer
// asked the shop for their data. authenticate.webhook answers 401 to a request Shopify did not sign.
// The app keeps no customer data yet (prisma/schema.prisma holds sessions only), so there is nothing to send.
// TODO: once the app stores customer data, send it to the shop owner within 30 days.
export const action = async ({ request }: ActionFunctionArgs) => {
  const { shop, topic } = await authenticate.webhook(request);
  console.log(`Received ${topic} webhook for ${shop}`);
  return new Response();
};
