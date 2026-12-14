CREATE TABLE `activity_evidence` (
	`id` int AUTO_INCREMENT NOT NULL,
	`userId` int NOT NULL,
	`operation` varchar(64) NOT NULL,
	`status` enum('success','error','blocked') NOT NULL,
	`mode` varchar(32) NOT NULL,
	`endpoint` varchar(255) NOT NULL,
	`publicDid` varchar(255),
	`roomCount` int,
	`summary` varchar(255) NOT NULL,
	`details` text,
	`createdAt` timestamp NOT NULL DEFAULT (now()),
	CONSTRAINT `activity_evidence_id` PRIMARY KEY(`id`)
);
