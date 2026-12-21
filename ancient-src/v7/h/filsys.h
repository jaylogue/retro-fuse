/*
 * Structure of the super-block
 *
 * retro-fuse: this is the in-core form of the super-block.  Its on-disk
 * layout depends on NICFREE (set at runtime), so it is converted with
 * v7_sbunpack()/v7_sbpack() (v7adapt.c) when read from or written to disk.
 */
struct	filsys {
	uint16_t s_isize;	/* size in blocks of i-list */
	daddr_t	s_fsize;   	/* size in blocks of entire volume */
	short  	s_nfree;   	/* number of addresses in s_free */
	daddr_t	s_free[V7_MAXNICFREE];/* free block list (NICFREE used) */
	int16_t	s_ninode;  	/* number of i-nodes in s_inode */
	ino_t  	s_inode[NICINOD];/* free i-node list */
	char   	s_flock;   	/* lock during free list manipulation */
	char   	s_ilock;   	/* lock during i-list manipulation */
	char   	s_fmod;    	/* super block modified flag */
	char   	s_ronly;   	/* mounted read-only flag */
	time_t 	s_time;    	/* last super block update */
	/* remainder not maintained by this version of the system */
	daddr_t	s_tfree;   	/* total free blocks*/
	ino_t  	s_tinode;  	/* total free inodes */
	int16_t	s_m;       	/* interleave factor */
	int16_t	s_n;       	/* " " */
	char   	s_fname[6];	/* file system name */
	char   	s_fpack[6];	/* file system pack name */
	/* MUTOS 1700 only */
	char   	s_clean;   	/* S_CLEAN if structure is properly closed */
} __attribute__((packed));

#define	S_CLEAN	0106		/* MUTOS: arbitrary magic value  */
