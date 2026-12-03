export type BoardProspectTouch = {
  readonly stepIndex?: number;
  readonly sentAt?: string;
  readonly subject?: string;
  readonly preview?: string;
  readonly threadId?: string;
};


export type BoardProspect = {
  readonly prospectId: string;
  readonly name: string;
  readonly type?: string;
  readonly district?: string;
  readonly neighbour?: string;
  readonly stage?: string;
  readonly source?: string;
  readonly website?: string;
  readonly phone?: string;
  readonly email?: string;
  readonly contact?: string | null;
  readonly placeId?: string;
  readonly score?: number;
  readonly fitNote?: string;
  readonly ownerNote?: string;
  readonly touches?: readonly BoardProspectTouch[];
  readonly nextTouchAt?: string;
  readonly lastThreadId?: string;
  readonly qualifiedAt?: string;
  readonly createdAt?: string;
  readonly updatedAt?: string;
  readonly possibleDuplicates?: readonly { readonly prospectId: string; readonly name?: string; readonly stage?: string }[];
};


export type BoardProspectWrite = {
  readonly stage?: string;
  readonly contact?: string;
  readonly type?: string;
  readonly note?: string;
};
