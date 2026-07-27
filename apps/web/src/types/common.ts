export interface BaseEntity {
  id: string;
  createdAt: string;
  updatedAt: string;
}

export interface NamedEntity extends BaseEntity {
  name: string;
  description?: string;
}

export interface TimestampedEntity extends BaseEntity {
  createdAt: string;
  updatedAt: string;
  deletedAt?: string;
}
