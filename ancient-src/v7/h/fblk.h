struct fblk
{
	int16_t    	df_nfree;
	daddr_t	df_free[V7_MAXNICFREE];	/* NICFREE entries used */
} __attribute__((packed));
