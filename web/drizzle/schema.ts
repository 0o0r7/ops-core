import { int, mysqlEnum, mysqlTable, text, timestamp, varchar } from "drizzle-orm/mysql-core";

export const users = mysqlTable("users", {
  id: int("id").autoincrement().primaryKey(),
  openId: varchar("openId", { length: 64 }).notNull().unique(),
  name: text("name"),
  email: varchar("email", { length: 320 }),
  loginMethod: varchar("loginMethod", { length: 64 }),
  role: mysqlEnum("role", ["user", "admin"]).default("user").notNull(),
  createdAt: timestamp("createdAt").defaultNow().notNull(),
  updatedAt: timestamp("updatedAt").defaultNow().onUpdateNow().notNull(),
  lastSignedIn: timestamp("lastSignedIn").defaultNow().notNull(),
});

export const activityEvidence = mysqlTable("activity_evidence", {
  id: int("id").autoincrement().primaryKey(),
  userId: int("userId").notNull(),
  operation: varchar("operation", { length: 64 }).notNull(),
  status: mysqlEnum("status", ["success", "error", "blocked"]).notNull(),
  mode: varchar("mode", { length: 32 }).notNull(),
  endpoint: varchar("endpoint", { length: 255 }).notNull(),
  publicDid: varchar("publicDid", { length: 255 }),
  roomCount: int("roomCount"),
  summary: varchar("summary", { length: 255 }).notNull(),
  details: text("details"),
  createdAt: timestamp("createdAt").defaultNow().notNull(),
});

export type User = typeof users.$inferSelect;
export type InsertUser = typeof users.$inferInsert;
export type ActivityEvidence = typeof activityEvidence.$inferSelect;
export type InsertActivityEvidence = typeof activityEvidence.$inferInsert;
