export interface ReviewComment {
    line: number;
    review_comment: string;
    id: string;
    status?: 'accepted' | 'rejected' | 'pending';
    severity?: string;
    categories?: string;
}