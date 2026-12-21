#!/usr/bin/env python3

#
# Copyright 2026 apollo630
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

#
# @file  Test cases for the retro-fuse v7 handler with block sizes other
#        than 512 (-o blocksize) and the MUTOS 1700 layout (-o mutos).
#
# No simulator is available for these filesystems, so instead of checking
# the filesystem on an original system, the final test reads the image with
# an independent Python implementation of the on-disk format and checks its
# consistency (similar to icheck).
#

import struct
import unittest
from FileIOTests import FileIOTests
from RetroFuseTestBase import RetroFuseTestBase

from __main__ import testOpts

class V7FsImage:
    '''Minimal reader for a v7 filesystem image with any block size, in the
       v7 (NICFREE 50) or MUTOS 1700 (NICFREE 100, s_clean, s_tfree/s_tinode)
       superblock layout.  Longs are in PDP-11 word order.'''

    S_CLEAN = 0o106
    IFMT = 0o170000
    IFDIR = 0o040000
    IFCHR = 0o020000
    IFBLK = 0o060000

    def __init__(self, fileName, offset=0, bsize=512, mutos=False):
        '''offset is in 512-byte blocks'''
        self.BSIZE = bsize
        self.NICFREE = 100 if mutos else 50
        self.INOPB = bsize // 64
        self.NINDIR = bsize // 4
        self.mutos = mutos
        with open(fileName, 'rb') as f:
            f.seek(offset * 512)
            self.img = f.read()
        sb = self.block(1)
        self.isize = struct.unpack_from('<H', sb, 0)[0]
        self.fsize = self.long(sb, 2)
        self.nfree = struct.unpack_from('<h', sb, 6)[0]
        self.free = [ self.long(sb, 8 + 4*i) for i in range(self.NICFREE) ]
        o = 8 + 4*self.NICFREE
        self.ninode = struct.unpack_from('<h', sb, o)[0]
        o += 2 + 2*100 + 4
        self.time = self.long(sb, o)
        self.tfree = self.long(sb, o + 4)
        self.tinode = struct.unpack_from('<H', sb, o + 8)[0]
        self.clean = sb[o + 26] if mutos else None

    def block(self, n):
        return self.img[n*self.BSIZE:(n+1)*self.BSIZE]

    @staticmethod
    def long(buf, off):
        hi, lo = struct.unpack_from('<HH', buf, off)
        return (hi << 16) | lo

    def inode(self, ino):
        b = self.block((ino + 2*self.INOPB - 1) // self.INOPB)
        d = b[((ino + 2*self.INOPB - 1) % self.INOPB) * 64:][:64]
        mode = struct.unpack_from('<H', d, 0)[0]
        size = self.long(d, 8)
        a = d[12:12+39]
        addr = [ (a[3*k] << 16) | a[3*k+1] | (a[3*k+2] << 8) for k in range(13) ]
        return mode, size, addr

    def freeListBlocks(self):
        '''Returns the list of blocks on the free list.'''
        blocks = []
        n, lst = self.nfree, self.free
        while True:
            if n < 0 or n > self.NICFREE:
                raise Exception('bad free count %d' % n)
            nxt = lst[0]
            blocks += [ b for b in lst[1:n] ]
            if n == 0 or nxt == 0:
                break
            blocks.append(nxt)
            if len(blocks) > self.fsize:
                raise Exception('loop in free list')
            fb = self.block(nxt)
            n = struct.unpack_from('<h', fb, 0)[0]
            lst = [ self.long(fb, 2 + 4*i) for i in range(self.NICFREE) ]
        return blocks

    def inodeBlocks(self, ino):
        '''Returns all blocks (data and indirect) used by an inode.'''
        mode, size, addr = self.inode(ino)
        if (mode & self.IFMT) in (self.IFCHR, self.IFBLK):
            return []
        blocks = []
        def walk(bn, level):
            if bn == 0:
                return
            blocks.append(bn)
            if level > 0:
                b = self.block(bn)
                for k in range(self.NINDIR):
                    walk(self.long(b, 4*k), level - 1)
        for k in range(13):
            walk(addr[k], 0 if k < 10 else k - 9)
        return blocks

    def check(self):
        '''Checks the image, returns a list of error strings.'''
        errs = []
        if self.mutos and self.clean != self.S_CLEAN:
            errs.append('s_clean is 0%o, expected 0%o' % (self.clean, self.S_CLEAN))
        ninodes = (self.isize - 2) * self.INOPB
        used = {}
        freeInodes = 0
        for ino in range(1, ninodes + 1):
            if self.inode(ino)[0] == 0:
                freeInodes += 1
                continue
            for b in self.inodeBlocks(ino):
                if b < self.isize or b >= self.fsize:
                    errs.append('inode %d: bad block %d' % (ino, b))
                elif b in used:
                    errs.append('inode %d: dup block %d (also inode %d)' % (ino, b, used[b]))
                else:
                    used[b] = ino
        freeBlocks = self.freeListBlocks()
        for b in freeBlocks:
            if b < self.isize or b >= self.fsize:
                errs.append('free list: bad block %d' % b)
            elif b in used:
                errs.append('free list: block %d in use by inode %d' % (b, used[b]))
        if len(set(freeBlocks)) != len(freeBlocks):
            errs.append('free list: duplicate blocks')
        missing = (self.fsize - self.isize) - len(used) - len(set(freeBlocks))
        if missing != 0:
            errs.append('%d blocks missing' % missing)
        if self.mutos and self.tfree != len(freeBlocks):
            errs.append('s_tfree is %d, free list has %d blocks' % (self.tfree, len(freeBlocks)))
        if self.mutos and self.tinode != freeInodes:
            errs.append('s_tinode is %d, %d inodes are free' % (self.tinode, freeInodes))
        return errs


class V7BlockSizeTestBase(RetroFuseTestBase, FileIOTests):
    '''Common code for the file I/O tests with other block sizes.
       Note that the majority of tests are implemented in the FileIOTests base class.
    '''

    fsInitOpts = [ '-oinitfs' ]
    blockSize = 512
    mutos = False
    # fssize and fsoffset are in filesystem blocks
    fsSize = 40000
    fsOffset = 100

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        super().initFS()

    def setUp(self):
        super().setUp()
        self.targetDir = type(self).mountDir

        # v7 filesystem only supports truncation to 0
        self.testConfig.TruncateFile.Ratios = [ 0 ]

    def test_99_FilesystemCheck(self):
        '''Filesystem Check
           Reads the filesystem image with an independent reader and checks
           block allocation and the free list (and, for MUTOS, s_tfree,
           s_tinode and s_clean).
           '''

        type(self).unmountFS()

        fs = V7FsImage(self.fsImage, offset=self.fsOffset * self.blockSize // 512, bsize=self.blockSize, mutos=self.mutos)
        self.assertEqual(fs.fsize, self.fsSize)
        errs = fs.check()
        self.assertEqual(errs, [])


class V7MutosFileIOTests(V7BlockSizeTestBase, unittest.TestCase):
    '''File I/O tests for retro-fuse v7 handler, MUTOS 1700 layout (-o mutos, 1024-byte blocks).'''
    blockSize = 1024
    mutos = True
    fsMountOpts = [ '-omutos,fssize=40000,fsoffset=100,use_ino' ]


class V7Block1KFileIOTests(V7BlockSizeTestBase, unittest.TestCase):
    '''File I/O tests for retro-fuse v7 handler with 1024-byte blocks and the
       standard v7 superblock layout (-o blocksize=1024).'''
    blockSize = 1024
    fsMountOpts = [ '-oblocksize=1024,fssize=40000,fsoffset=100,use_ino' ]
