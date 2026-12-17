export const announcementCategories = {
  news: "News",
  system_update: "System update",
  feature_update: "Feature update",
} as const;

export type AnnouncementCategory = keyof typeof announcementCategories;

export type Announcement = {
  id: number;
  title: string;
  category: AnnouncementCategory;
  body: string;
  published_at: string | null;
  announcement_date: string | null;
  files: { id: number; kind: "qr" | "attachment"; filename: string; media_type?: string; size: number }[];
};

export function deduplicateAnnouncementFiles(files: Announcement["files"]) {
  const seenFilenames = new Set<string>();
  return files.filter((file) => {
    const filename = file.filename.toLowerCase();
    if (seenFilenames.has(filename)) return false;
    seenFilenames.add(filename);
    return true;
  });
}
