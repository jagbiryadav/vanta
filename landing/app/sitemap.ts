import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    {
      url: "https://vanta.run",
      lastModified: new Date(),
      changeFrequency: "weekly",
      priority: 1
    }
  ];
}
